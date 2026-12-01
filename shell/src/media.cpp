#include "media.h"

#include "process.h"

#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QJSEngine>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStandardPaths>

QString Media::defaultProgram()
{
    return qEnvironmentVariable("POLARIS_MEDIA", QStringLiteral("polaris-media"));
}

Media::Media(const QString &program, QObject *parent) : QObject(parent), m_program(program)
{
    m_installed = !program.isEmpty() && !QStandardPaths::findExecutable(program).isEmpty();
    m_plex = {{"running", false}, {"code", QString()}, {"url", QString()}, {"error", QString()},
              {"linked", false}};
    m_slow.setInterval(60000);
    connect(&m_slow, &QTimer::timeout, this, &Media::poll);
    m_fast.setInterval(1000);
    connect(&m_fast, &QTimer::timeout, this, &Media::poll);
}

void Media::setActive(bool on)
{
    if (on == m_active)
        return;
    m_active = on;
    emit activeChanged();
    if (on) {
        m_slow.start();
        poll();
    } else {
        m_slow.stop();
    }
}

void Media::setRefreshing(bool on)
{
    // while a refresh runs in the background its results arrive piece by piece
    if (on)
        m_fast.start();
    else
        m_fast.stop();
    if (on == m_refreshing)
        return;
    m_refreshing = on;
    emit refreshingChanged();
}

void Media::setContinueJson(const QByteArray &json)
{
    const QJsonObject o = QJsonDocument::fromJson(json).object();
    if (!o.value("items").isArray())
        return;
    QVariantList items;
    const auto entries = o.value("items").toArray();
    for (const auto &e : entries) {
        QJsonObject item = e.toObject();
        const QString id = item.value("id").toString();
        if (id.isEmpty() || id.startsWith(QLatin1Char('-')))
            continue;
        for (const char *key : {"backdrop", "thumbnail"}) {
            const QString path = item.value(key).toString();
            if (!path.isEmpty() && !(QDir::isAbsolutePath(path) && QFileInfo(path).isFile()))
                item.insert(key, QString());
        }
        item.insert("progress", qBound(0.0, item.value("progress").toDouble(), 1.0));
        items << item.toVariantMap();
    }
    const QVariantList states = o.value("servers").toArray().toVariantList();
    QString error;
    for (const auto &s : states)
        if (error.isEmpty() && !s.toMap().value("error").toString().isEmpty())
            error = s.toMap().value("name").toString() + QStringLiteral(": ") + s.toMap().value("error").toString();
    if (items != m_items) {
        m_items = items;
        emit itemsChanged();
    }
    if (states != m_states || error != m_error) {
        m_states = states;
        m_error = error;
        emit statesChanged();
    }
}

void Media::poll()
{
    if (!m_installed || m_polling)
        return;
    m_polling = true;
    QStringList args{"continue", "--json"};
    if (m_refreshing)
        args << "--no-refresh";
    proc::run(this, m_program, args, [this](const proc::Result &r) {
        m_polling = false;
        if (!r.ok()) {
            setRefreshing(false);
            return;
        }
        const QByteArray json = r.out.toUtf8();
        setContinueJson(json);
        setRefreshing(QJsonDocument::fromJson(json).object().value("refreshing").toBool());
    }, 20000);
}

void Media::refreshAll()
{
    if (!m_installed)
        return;
    setRefreshing(true);
    proc::run(this, m_program, {"refresh", "--quiet"}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        setRefreshing(false);
        poll();
    }, 180000);
}

void Media::listServers()
{
    if (!m_installed)
        return;
    proc::run(this, m_program, {"list", "--json"}, [this](const proc::Result &r) {
        if (!r.ok()) {
            emit failed(r.message());
            return;
        }
        const QVariantList next = QJsonDocument::fromJson(r.out.toUtf8()).array().toVariantList();
        if (next != m_servers) {
            m_servers = next;
            emit serversChanged();
        }
    });
}

static void answer(const QPointer<QObject> &owner, const QJSValue &done, const QVariantMap &reply)
{
    if (!owner || !done.isCallable())
        return;
    QJSEngine *engine = qjsEngine(owner);
    if (!engine)
        return;
    const QJSValue result = QJSValue(done).call({engine->toScriptValue(reply)});
    if (result.isError())
        qWarning().noquote() << "media.qml callback:" << result.toString();
}

void Media::add(QObject *owner, const QString &type, const QString &url, const QJSValue &done)
{
    QPointer<QObject> guard(owner);
    proc::run(this, m_program, {"add", "--type", type, QStringLiteral("--url=") + url},
              [this, guard, done](const proc::Result &r) {
        const QString id = r.out.trimmed().section(QLatin1Char('\n'), -1);
        const bool ok = r.ok() && !id.isEmpty() && !id.startsWith(QLatin1Char('-'));
        listServers();
        answer(guard, done, {{"ok", ok}, {"id", ok ? id : QString()}, {"text", ok ? QString() : r.message()}});
    }, 40000);
}

void Media::login(QObject *owner, const QString &id, const QString &user, const QString &password,
                  const QJSValue &done)
{
    QPointer<QObject> guard(owner);
    if (id.isEmpty() || id.startsWith(QLatin1Char('-')))
        return;
    QByteArray secret = password.toUtf8();
    secret.replace('\n', "");
    secret.replace('\r', "");
    proc::run(this, m_program, {"login", id, QStringLiteral("--user=") + user},
              [this, guard, done](const proc::Result &r) {
        listServers();
        if (r.ok())
            refreshAll();
        answer(guard, done, {{"ok", r.ok()}, {"text", r.ok() ? QString() : r.message()}});
    }, 40000, secret + '\n');
}

void Media::remove(QObject *owner, const QString &id, const QJSValue &done)
{
    QPointer<QObject> guard(owner);
    if (id.isEmpty() || id.startsWith(QLatin1Char('-')))
        return;
    proc::run(this, m_program, {"remove", id}, [this, guard, done](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        listServers();
        poll();
        answer(guard, done, {{"ok", r.ok()}, {"text", r.ok() ? QString() : r.message()}});
    }, 60000);
}

void Media::play(const QString &id)
{
    if (id.isEmpty() || id.startsWith(QLatin1Char('-')))
        return;
    proc::run(this, m_program, {"play", id, "--json"}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
    }, 60000);
}

void Media::setPlex(const QVariantMap &state)
{
    for (auto it = state.begin(); it != state.end(); ++it)
        m_plex.insert(it.key(), it.value());
    emit plexChanged();
}

void Media::readPlex()
{
    while (m_plexProcess && m_plexProcess->canReadLine()) {
        const QJsonObject o = QJsonDocument::fromJson(m_plexProcess->readLine()).object();
        const QString event = o.value("event").toString();
        if (event == QLatin1String("code")) {
            setPlex({{"code", o.value("code").toString()}, {"url", o.value("url").toString()}});
        } else if (event == QLatin1String("linked")) {
            setPlex({{"linked", true}});
            listServers();
            refreshAll();
        }
    }
}

// The sign-in at Plex takes minutes: the process is read line by line and killed on cancel.
void Media::plexStart()
{
    plexCancel();
    auto *p = new QProcess(this);
    m_plexProcess = p;
    setPlex({{"running", true}, {"code", QString()}, {"url", QString()}, {"error", QString()},
             {"linked", false}});
    p->setStandardInputFile(QProcess::nullDevice());
    connect(p, &QProcess::readyReadStandardOutput, this, [this, p] {
        if (p == m_plexProcess)
            readPlex();
    });
    connect(p, &QProcess::finished, this, [this, p](int code, QProcess::ExitStatus status) {
        if (p == m_plexProcess) {
            readPlex();
            const QString err = QString::fromUtf8(p->readAllStandardError()).trimmed();
            const bool ok = code == 0 && status == QProcess::NormalExit;
            setPlex({{"running", false},
                     {"error", ok ? QString() : err.isEmpty() ? tr("Linking with Plex failed.")
                                                              : err.section(QLatin1Char('\n'), -1)}});
        }
        p->deleteLater();
    });
    connect(p, &QProcess::errorOccurred, this, [this, p](QProcess::ProcessError e) {
        if (e != QProcess::FailedToStart || p != m_plexProcess)
            return;
        proc::Result r;
        r.program = m_program;
        setPlex({{"running", false}, {"error", r.message()}});
        p->deleteLater();
    }, Qt::QueuedConnection);
    p->start(m_program, {"plex-link", "--json"});
}

void Media::plexCancel()
{
    if (QProcess *p = std::exchange(m_plexProcess, nullptr)) {
        if (p->state() != QProcess::NotRunning)
            p->terminate();
        QTimer::singleShot(2000, p, [p] { p->kill(); });
        if (p->state() == QProcess::NotRunning)
            p->deleteLater();
        setPlex({{"running", false}, {"code", QString()}});
    }
}
