// Client of the polaris-compositor line-delimited JSON socket.
#pragma once
#include <QJsonObject>
#include <QLocalSocket>
#include <QObject>
#include <QQueue>
#include <QSize>
#include <QTimer>
#include <QVariantList>
#include <functional>

class CompositorClient : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool connected READ connected NOTIFY connectedChanged)
    Q_PROPERTY(QVariantList windows READ windows NOTIFY windowsChanged)
    // the application shown last (0 if none is running): where "back" leads
    Q_PROPERTY(int lastApp READ lastApp NOTIFY windowsChanged)
public:
    using Reply = std::function<void(const QJsonObject &)>;

    explicit CompositorClient(const QString &path = defaultSocketPath(), QObject *parent = nullptr);
    ~CompositorClient() override;
    static QString defaultSocketPath();

    void start();
    void setRetryInterval(int ms) { m_retry.setInterval(ms); }
    bool connected() const { return m_ready; }
    QVariantList windows() const { return m_windows; }
    QSize outputSize() const { return m_output; }
    int lastApp() const;
    void request(const QJsonObject &cmd, Reply reply = {});

    Q_INVOKABLE void activate(int id);
    Q_INVOKABLE void closeWindow(int id);
    Q_INVOKABLE void goHome();

signals:
    void connectedChanged();
    void windowsChanged();
    void outputChanged();
    void homeRequested();
    void menuRequested();
    // the pointer rested in the hot corner; from = the window left, 0 if it was the shell
    void overviewRequested(int from);
    void commandFailed(const QString &message);

private:
    void onConnected();
    void onDisconnected();
    void onReadyRead();
    void handleLine(const QByteArray &line);
    void fetchState();
    void setWindows(const QJsonArray &a);

    QString m_path;
    QLocalSocket m_socket;
    QTimer m_retry;
    QQueue<Reply> m_pending;
    QByteArray m_buffer;
    QVariantList m_windows;
    QList<int> m_recent;        // application windows, most recently shown last
    QSize m_output;
    bool m_ready = false;
};
