// Minimal in-process stand-in for polaris-compositor's IPC socket.
#pragma once
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalServer>
#include <QLocalSocket>

class FakeCompositor : public QObject {
    Q_OBJECT
public:
    QLocalServer server;
    QList<QJsonObject> requests;
    QList<QLocalSocket *> clients;
    QJsonArray windows;
    QJsonObject overscan{{"top", 0}, {"right", 0}, {"bottom", 0}, {"left", 0}};
    int width = 1920, height = 1080;
    bool calibration = false;

    ~FakeCompositor() override
    {
        // sockets are destroyed with the server, after the members above are gone
        for (auto *s : std::as_const(clients))
            s->disconnect(this);
    }

    bool listen(const QString &path)
    {
        QLocalServer::removeServer(path);
        connect(&server, &QLocalServer::newConnection, this, [this] {
            auto *s = server.nextPendingConnection();
            clients << s;
            connect(s, &QLocalSocket::disconnected, this, [this, s] { clients.removeAll(s); s->deleteLater(); });
            connect(s, &QLocalSocket::readyRead, this, [this, s] {
                while (s->canReadLine())
                    handle(s, QJsonDocument::fromJson(s->readLine()).object());
            });
        });
        return server.listen(path);
    }
    void send(QLocalSocket *s, const QJsonObject &o)
    {
        s->write(QJsonDocument(o).toJson(QJsonDocument::Compact) + '\n');
        s->flush();
    }
    void event(const QJsonObject &o)
    {
        for (auto *s : std::as_const(clients))
            send(s, o);
    }
    QStringList commands() const
    {
        QStringList r;
        for (const auto &q : requests)
            r << q["cmd"].toString();
        return r;
    }
    void handle(QLocalSocket *s, const QJsonObject &q)
    {
        requests << q;
        const auto cmd = q["cmd"].toString();
        QJsonObject r{{"ok", true}};
        if (cmd == "get_state") {
            r["output"] = QJsonObject{{"width", width}, {"height", height}};
            r["overscan"] = overscan;
            r["calibration"] = calibration;
            r["windows"] = windows;
        } else if (cmd == "list_windows") {
            r["windows"] = windows;
        } else if (cmd == "set_overscan") {
            for (const char *k : {"top", "right", "bottom", "left"})
                overscan[k] = q[k].toInt();
            r["overscan"] = overscan;
        } else if (cmd == "set_calibration") {
            calibration = q["enabled"].toBool();
        } else if (cmd == "close" && q["id"].toInt() == 99) {
            r = QJsonObject{{"ok", false}, {"error", "no such window"}};
        }
        send(s, r);
    }
};
