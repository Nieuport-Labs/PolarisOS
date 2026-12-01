// Application catalog and actions, backed by polaris-launch.
#pragma once
#include <QObject>
#include <QStringList>
#include <QVariantList>

class Config;

class Apps : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList all READ all NOTIFY appsChanged)
    Q_PROPERTY(QVariantList home READ home NOTIFY homeChanged)
    Q_PROPERTY(QVariantList recent READ recent NOTIFY recentChanged)
    Q_PROPERTY(QStringList busy READ busy NOTIFY busyChanged)
    // id -> percent of an installation which tells how far it is
    Q_PROPERTY(QVariantMap progress READ progress NOTIFY progressChanged)
    Q_PROPERTY(bool loaded READ loaded NOTIFY loadedChanged)
    Q_PROPERTY(QString error READ error NOTIFY errorChanged)
    // {"brave": {installed, source: ""|"user"|"system", version, progress: -1..100}}
    Q_PROPERTY(QVariantMap engines READ engines NOTIFY enginesChanged)
public:
    Apps(Config *config, const QString &launcher, QObject *parent = nullptr);
    static QString defaultLauncher();                       // $POLARIS_LAUNCH or "polaris-launch"
    static QString normaliseUrl(const QString &input);      // "" when not a usable web address

    QVariantList all() const { return m_all; }
    QVariantList home() const { return m_home; }
    QVariantList recent() const { return m_recent; }
    QStringList busy() const { return m_busy; }
    QVariantMap progress() const { return m_progress; }
    // one entry for each service: the installed application, otherwise the web version
    Q_INVOKABLE QVariantList grouped(const QVariantList &apps) const;
    // the other packages of the same service
    Q_INVOKABLE QVariantList variants(const QString &id) const;
    bool loaded() const { return m_loaded; }
    QString error() const { return m_error; }

    QVariantMap engines() const { return m_engines; }
    // the browser that can be downloaded into the home directory
    Q_INVOKABLE void refreshEngines();
    Q_INVOKABLE void installEngine(const QString &name);
    Q_INVOKABLE void uninstallEngine(const QString &name);

    void setListJson(const QByteArray &json);
    void setRecentJson(const QByteArray &json);

    Q_INVOKABLE QVariantMap app(const QString &id) const;
    Q_INVOKABLE QVariantMap appForWindow(const QString &appId, const QString &title) const;
    Q_INVOKABLE bool isOnHome(const QString &id) const;
    Q_INVOKABLE void addToHome(const QString &id);
    Q_INVOKABLE bool removeFromHome(const QString &id);
    Q_INVOKABLE bool moveOnHome(const QString &id, int delta);
    Q_INVOKABLE void moveToStart(const QString &id);

    Q_INVOKABLE void refresh();
    Q_INVOKABLE void launch(const QString &id);
    Q_INVOKABLE void install(const QString &id);
    Q_INVOKABLE void uninstall(const QString &id);
    Q_INVOKABLE void remove(const QString &id);
    Q_INVOKABLE void setServerUrl(const QString &id, const QString &url); // self-hosted web apps
    Q_INVOKABLE void addCustom(const QString &name, const QString &url, const QString &color);
    Q_INVOKABLE void openBazaar();
    Q_INVOKABLE QString checkUrl(const QString &input) const { return normaliseUrl(input); }

signals:
    void appsChanged();
    void homeChanged();
    void recentChanged();
    void busyChanged();
    void progressChanged();
    void loadedChanged();
    void errorChanged();
    void enginesChanged();
    void actionFinished(const QString &action, const QString &id, bool ok, const QString &message);

private:
    void rebuildHome();
    void rebuildRecent();
    QStringList homeIds() const;
    QStringList editableFavorites() const;
    void saveFavorites(const QStringList &ids);
    void act(const QString &action, const QString &id, const QStringList &args, int timeoutMs);
    void spawn(const QString &id, const QString &program, const QStringList &args);
    void setError(const QString &e);

    Config *m_config;
    QString m_launcher;
    QVariantList m_all, m_home, m_recent;
    QVariantMap m_engines;
    bool m_enginesBusy = false;
    bool m_enginesAgain = false;
    QList<QPair<QString, qint64>> m_recentRaw;
    QStringList m_busy;
    QVariantMap m_progress;
    bool m_loaded = false;
    bool m_refreshing = false;
    bool m_refreshAgain = false;
    QString m_error;
};
