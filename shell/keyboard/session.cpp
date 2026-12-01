#include "session.h"

#include "compositor.h"

#include <QLocalSocket>
#include <QThread>
#include <QVariantMap>

bool SingleInstance::claim(const QString &runtimeDir)
{
    const QString base = runtimeDir + QStringLiteral("/polaris-keyboard");
    m_lock = std::make_unique<QLockFile>(base + QStringLiteral(".lock"));
    m_lock->setStaleLockTime(0); // only a dead owner makes the lock stale
    if (!m_lock->tryLock(0) && m_lock->error() == QLockFile::LockFailedError) {
        m_lock.reset();
        QLocalSocket other;
        // the owner may be a moment short of listening
        for (int attempt = 0; attempt < 20; ++attempt) {
            other.connectToServer(base + QStringLiteral(".sock"));
            if (other.waitForConnected(100)) {
                other.write("close\n");
                other.waitForBytesWritten(500);
                break;
            }
            QThread::msleep(50);
        }
        return false;
    }
    QLocalServer::removeServer(base + QStringLiteral(".sock"));
    m_server.setSocketOptions(QLocalServer::UserAccessOption);
    connect(&m_server, &QLocalServer::newConnection, this, [this] {
        while (QLocalSocket *client = m_server.nextPendingConnection()) {
            auto read = [this, client] {
                if (client->canReadLine() && client->readLine() == "close\n")
                    emit closeRequested();
            };
            connect(client, &QLocalSocket::readyRead, this, read);
            connect(client, &QLocalSocket::disconnected, client, &QObject::deleteLater);
            read();
        }
    });
    if (!m_server.listen(base + QStringLiteral(".sock")))
        qWarning("polaris-keyboard: cannot listen, running it again will not close this window");
    return true;
}

ShellWatcher::ShellWatcher(CompositorClient *compositor, QObject *parent) : QObject(parent)
{
    connect(compositor, &CompositorClient::homeRequested, this, &ShellWatcher::leave);
    connect(compositor, &CompositorClient::menuRequested, this, &ShellWatcher::leave);
    connect(compositor, &CompositorClient::overviewRequested, this, &ShellWatcher::leave);
    // the shell can also come back on its own, e.g. when the application closes
    connect(compositor, &CompositorClient::windowsChanged, this, [this, compositor] {
        bool home = false;
        const QVariantList windows = compositor->windows();
        if (windows.isEmpty())
            return;
        for (const auto &v : windows) {
            const QVariantMap w = v.toMap();
            if (w.value("active").toBool() && w.value("home").toBool())
                home = true;
        }
        const bool arrived = home && m_homeActive == 0;
        m_homeActive = home;
        if (arrived)
            emit leave();
    });
}
