// Continue watching and media servers, backed by polaris-media (see docs/MEDIA.md).
// Passwords go in through standard input only.
#pragma once
#include <QJSValue>
#include <QObject>
#include <QPointer>
#include <QProcess>
#include <QTimer>
#include <QVariantList>
#include <QVariantMap>

class Media : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool installed READ installed CONSTANT)
    Q_PROPERTY(QVariantList items READ items NOTIFY itemsChanged)
    Q_PROPERTY(QVariantList states READ states NOTIFY statesChanged)
    Q_PROPERTY(QVariantList servers READ servers NOTIFY serversChanged)
    Q_PROPERTY(bool refreshing READ refreshing NOTIFY refreshingChanged)
    Q_PROPERTY(bool active READ active WRITE setActive NOTIFY activeChanged)
    Q_PROPERTY(QVariantMap plex READ plex NOTIFY plexChanged)
    Q_PROPERTY(QString error READ error NOTIFY statesChanged)
public:
    explicit Media(const QString &program = defaultProgram(), QObject *parent = nullptr);
    static QString defaultProgram(); // $POLARIS_MEDIA or "polaris-media"

    bool installed() const { return m_installed; }
    QVariantList items() const { return m_items; }
    QVariantList states() const { return m_states; }
    QVariantList servers() const { return m_servers; }
    bool refreshing() const { return m_refreshing; }
    bool active() const { return m_active; }
    QVariantMap plex() const { return m_plex; }
    QString error() const { return m_error; }
    // while active (home screen shown) the list is read again about once a minute
    void setActive(bool on);

    void setContinueJson(const QByteArray &json);

    Q_INVOKABLE void poll();           // continue --json; starts a refresh when stale
    Q_INVOKABLE void refreshAll();     // refresh --quiet
    Q_INVOKABLE void listServers();    // list --json
    // done({ok, id, text})
    Q_INVOKABLE void add(QObject *owner, const QString &type, const QString &url, const QJSValue &done);
    Q_INVOKABLE void login(QObject *owner, const QString &id, const QString &user, const QString &password,
                           const QJSValue &done);
    Q_INVOKABLE void remove(QObject *owner, const QString &id, const QJSValue &done);
    Q_INVOKABLE void play(const QString &id);
    Q_INVOKABLE void plexStart();
    Q_INVOKABLE void plexCancel();

signals:
    void itemsChanged();
    void statesChanged();
    void serversChanged();
    void refreshingChanged();
    void activeChanged();
    void plexChanged();
    void failed(const QString &message);

private:
    void run(const QStringList &args, bool quiet);
    void setRefreshing(bool on);
    void setPlex(const QVariantMap &state);
    void readPlex();

    QString m_program;
    bool m_installed = false;
    bool m_active = false;
    bool m_polling = false;
    bool m_refreshing = false;
    QVariantList m_items, m_states, m_servers;
    QString m_error;
    QVariantMap m_plex;
    QPointer<QProcess> m_plexProcess;
    QTimer m_slow, m_fast;
};
