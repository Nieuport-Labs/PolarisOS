// Accounts, login and the session, backed by polaris-accounts, polaris-greet and
// polaris-session-ctl (see docs/ACCOUNTS.md). PINs only ever go in through standard input.
#pragma once
#include <QJSValue>
#include <QObject>
#include <QVariantList>
#include <QVariantMap>
#include <functional>

class Accounts : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool installed READ installed CONSTANT)
    Q_PROPERTY(bool loaded READ loaded NOTIFY loadedChanged)
    Q_PROPERTY(bool available READ available NOTIFY changed)
    Q_PROPERTY(QVariantList list READ list NOTIFY changed)
    Q_PROPERTY(bool firstRun READ firstRun NOTIFY changed)
    Q_PROPERTY(QString autologin READ autologin NOTIFY changed)
    Q_PROPERTY(QString role READ role NOTIFY changed)
    Q_PROPERTY(QVariantMap me READ me NOTIFY changed)
    Q_PROPERTY(QVariantList sessions READ sessions NOTIFY sessionsChanged)
    Q_PROPERTY(QString error READ error NOTIFY changed)
public:
    struct Programs {
        QString accounts, greet, sessionControl;
        static Programs fromEnvironment(); // POLARIS_ACCOUNTS, POLARIS_GREET, POLARIS_SESSION_CTL
    };
    using Reply = std::function<void(const QVariantMap &)>;

    explicit Accounts(const Programs &programs = Programs::fromEnvironment(), QObject *parent = nullptr);

    const Programs &programs() const { return m_programs; }
    // false: there is no account service on this system at all (development)
    bool installed() const { return m_installed; }
    bool loaded() const { return m_loaded; }
    bool available() const { return m_available; }
    QVariantList list() const { return m_list; }
    bool firstRun() const { return m_firstRun; }
    QString autologin() const { return m_autologin; }
    QString role() const { return m_role; }
    QVariantMap me() const { return m_me; }
    QVariantList sessions() const { return m_sessions; }
    QString error() const { return m_error; }

    // one request to the service; the reply always has "ok", and "text" when it failed
    void send(const QVariantMap &request, QObject *context, Reply done);

    Q_INVOKABLE void refresh();
    Q_INVOKABLE void refreshSessions();
    // "done" is dropped when "owner" (the screen that asked) no longer exists
    Q_INVOKABLE void request(QObject *owner, const QVariantMap &request, const QJSValue &done);
    Q_INVOKABLE void login(QObject *owner, const QString &id, const QString &pin, const QString &session,
                           const QJSValue &done);
    // "logout" or "switch"
    Q_INVOKABLE void sessionControl(const QString &command);
    Q_INVOKABLE QVariantMap account(const QString &id) const;
    Q_INVOKABLE QString errorText(const QVariantMap &reply) const;
    Q_INVOKABLE QString waitText(int seconds) const;
    // a picture file scaled down and encoded for set_avatar; "" when it cannot be used
    Q_INVOKABLE QString encodeAvatar(const QString &path) const;

signals:
    void loadedChanged();
    void changed();
    void sessionsChanged();
    void failed(const QString &message);

private:
    QVariantMap parse(const QString &output, const QString &fallback) const;

    Programs m_programs;
    bool m_installed = false;
    bool m_loaded = false;
    bool m_available = false;
    bool m_refreshing = false;
    bool m_refreshAgain = false;
    bool m_firstRun = false;
    QVariantList m_list, m_sessions;
    QString m_autologin, m_role, m_error;
    QVariantMap m_me;
};
