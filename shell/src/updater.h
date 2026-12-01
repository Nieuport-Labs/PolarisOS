// Updates of the installed system and of the user's applications (polaris-update).
#pragma once
#include <QElapsedTimer>
#include <QObject>
#include <QTimer>
#include <QVariantMap>

class Updater : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool installed READ installed NOTIFY changed) // false in the live system
    Q_PROPERTY(QString version READ version NOTIFY changed)
    // the last check: {} not checked, else {version, snapshot, newer}
    Q_PROPERTY(QVariantMap offer READ offer NOTIFY changed)
    Q_PROPERTY(bool checking READ checking NOTIFY changed)
    Q_PROPERTY(QString checkError READ checkError NOTIFY changed)
    // "idle" | "starting" | "running" | "done" | "failed"
    Q_PROPERTY(QString state READ state NOTIFY changed)
    Q_PROPERTY(QString step READ step NOTIFY changed)
    Q_PROPERTY(int percent READ percent NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    // applications: "idle" | "running" | "done" | "failed"
    Q_PROPERTY(QString apps READ apps NOTIFY changed)
    Q_PROPERTY(QString appsMessage READ appsMessage NOTIFY changed)
public:
    explicit Updater(const QString &program, QObject *parent = nullptr);
    static QString defaultProgram(); // $POLARIS_UPDATE or "polaris-update"

    bool installed() const { return m_installed; }
    QString version() const { return m_version; }
    QVariantMap offer() const { return m_offer; }
    bool checking() const { return m_checking; }
    QString checkError() const { return m_checkError; }
    QString state() const { return m_state; }
    QString step() const { return m_step; }
    int percent() const { return m_percent; }
    QString message() const { return m_message; }
    QString apps() const { return m_apps; }
    QString appsMessage() const { return m_appsMessage; }

    Q_INVOKABLE void refresh();
    Q_INVOKABLE void check();
    Q_INVOKABLE void start();
    Q_INVOKABLE void updateApps();

signals:
    void changed();

private:
    void apply(const QByteArray &json);

    QString m_program;
    bool m_installed = false;
    QString m_version, m_checkError, m_step, m_message, m_appsMessage;
    QString m_state = QStringLiteral("idle"), m_apps = QStringLiteral("idle");
    QVariantMap m_offer;
    bool m_checking = false, m_polling = false;
    int m_percent = 0;
    qint64 m_run = 0, m_previous = 0;
    QTimer m_timer;
    QElapsedTimer m_since;
};
