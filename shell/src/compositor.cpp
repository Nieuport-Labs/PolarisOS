#include "compositor.h"

#include <QJsonArray>
#include <QJsonDocument>

CompositorClient::CompositorClient(const QString &path, QObject *parent) : QObject(parent), m_path(path)
{
    m_retry.setInterval(2000);
    connect(&m_retry, &QTimer::timeout, this, &CompositorClient::start);
    connect(&m_socket, &QLocalSocket::connected, this, &CompositorClient::onConnected);
    connect(&m_socket, &QLocalSocket::disconnected, this, &CompositorClient::onDisconnected);
    connect(&m_socket, &QLocalSocket::readyRead, this, &CompositorClient::onReadyRead);
}

CompositorClient::~CompositorClient()
{
    m_socket.disconnect(this);
    m_socket.abort();
}

QString CompositorClient::defaultSocketPath()
{
    const QString env = qEnvironmentVariable("POLARIS_SOCKET");
    if (!env.isEmpty())
        return env;
    return qEnvironmentVariable("XDG_RUNTIME_DIR") + QStringLiteral("/polaris-compositor.sock");
}

void CompositorClient::start()
{
    if (!m_retry.isActive() && !m_ready)
        m_retry.start();
    if (m_socket.state() == QLocalSocket::UnconnectedState)
        m_socket.connectToServer(m_path);
}

void CompositorClient::onConnected()
{
    m_retry.stop();
    m_ready = true;
    request({{"cmd", "subscribe"}});
    fetchState();
    request({{"cmd", "list_windows"}}, [this](const QJsonObject &r) {
        if (r.value("ok").toBool())
            setWindows(r.value("windows").toArray());
    });
    emit connectedChanged();
}

void CompositorClient::onDisconnected()
{
    m_ready = false;
    m_buffer.clear();
    const auto pending = std::exchange(m_pending, {});
    for (const auto &reply : pending)
        if (reply)
            reply({{"ok", false}, {"error", "connection lost"}});
    setWindows({});
    m_retry.start();
    emit connectedChanged();
}

void CompositorClient::request(const QJsonObject &cmd, Reply reply)
{
    if (!m_ready) {
        if (reply)
            QTimer::singleShot(0, this, [reply] { reply({{"ok", false}, {"error", "not connected"}}); });
        return;
    }
    m_pending.enqueue(reply);
    m_socket.write(QJsonDocument(cmd).toJson(QJsonDocument::Compact) + '\n');
    m_socket.flush();
}

void CompositorClient::onReadyRead()
{
    m_buffer += m_socket.readAll();
    qsizetype nl;
    while ((nl = m_buffer.indexOf('\n')) >= 0) {
        const QByteArray line = m_buffer.left(nl);
        m_buffer.remove(0, nl + 1);
        handleLine(line);
    }
    if (m_buffer.size() > 1 << 20) // never a legitimate message
        m_socket.abort();
}

void CompositorClient::handleLine(const QByteArray &line)
{
    const auto doc = QJsonDocument::fromJson(line);
    if (!doc.isObject())
        return;
    const QJsonObject o = doc.object();
    if (o.contains("event")) {
        const QString e = o.value("event").toString();
        if (e == QLatin1String("home"))
            emit homeRequested();
        else if (e == QLatin1String("menu"))
            emit menuRequested();
        else if (e == QLatin1String("windows"))
            setWindows(o.value("windows").toArray());
        else if (e == QLatin1String("state"))
            fetchState();
        return;
    }
    if (m_pending.isEmpty())
        return;
    if (const Reply reply = m_pending.dequeue())
        reply(o);
}

void CompositorClient::fetchState()
{
    request({{"cmd", "get_state"}}, [this](const QJsonObject &r) {
        const QJsonObject out = r.value("output").toObject();
        const QSize size(out.value("width").toInt(), out.value("height").toInt());
        if (!size.isEmpty() && size != m_output) {
            m_output = size;
            emit outputChanged();
        }
    });
}

void CompositorClient::setWindows(const QJsonArray &a)
{
    const QVariantList next = a.toVariantList();
    if (next == m_windows)
        return;
    m_windows = next;
    emit windowsChanged();
}

void CompositorClient::activate(int id)
{
    request({{"cmd", "activate"}, {"id", id}}, [this](const QJsonObject &r) {
        if (!r.value("ok").toBool())
            emit commandFailed(tr("The window could not be shown."));
    });
}

void CompositorClient::closeWindow(int id)
{
    request({{"cmd", "close"}, {"id", id}}, [this](const QJsonObject &r) {
        if (!r.value("ok").toBool())
            emit commandFailed(tr("The window could not be closed."));
    });
}

void CompositorClient::goHome()
{
    request({{"cmd", "home"}});
}
