// Installing the live system to a disk, backed by polaris-install.
#pragma once
#include <QElapsedTimer>
#include <QObject>
#include <QTimer>
#include <QVariantList>

class Installer : public QObject {
    Q_OBJECT
    // true only in the live system: an installed one has nothing to install
    Q_PROPERTY(bool available READ available NOTIFY disksChanged)
    // {id, name, size, model, bus, removable, usable, reason}
    Q_PROPERTY(QVariantList disks READ disks NOTIFY disksChanged)
    Q_PROPERTY(QString problem READ problem NOTIFY disksChanged) // why no disk can be listed
    // "idle" | "starting" | "running" | "done" | "failed"
    Q_PROPERTY(QString state READ state NOTIFY progressChanged)
    Q_PROPERTY(QString step READ step NOTIFY progressChanged)
    Q_PROPERTY(int percent READ percent NOTIFY progressChanged)
    Q_PROPERTY(QString message READ message NOTIFY progressChanged)
public:
    // an empty program: the installer is never available (the login screen)
    explicit Installer(const QString &program, QObject *parent = nullptr);
    static QString defaultProgram(); // $POLARIS_INSTALL or "polaris-install"

    bool available() const { return m_available; }
    QVariantList disks() const { return m_disks; }
    QString problem() const { return m_problem; }
    QString state() const { return m_state; }
    QString step() const { return m_step; }
    int percent() const { return m_percent; }
    QString message() const { return m_message; }

    Q_INVOKABLE void refresh();
    Q_INVOKABLE void start(const QString &diskId); // erases that disk

signals:
    void disksChanged();
    void progressChanged();

private:
    void poll();
    void apply(const QByteArray &json);
    void set(const QString &state, const QString &step, int percent, const QString &message);

    QString m_program;
    bool m_available = false;
    QVariantList m_disks;
    QString m_problem;
    QString m_state = QStringLiteral("idle"), m_step, m_message;
    int m_percent = 0;
    qint64 m_run = 0;      // the run the last status belonged to
    qint64 m_previous = 0; // while starting: a status of this run is stale
    bool m_listing = false, m_polling = false;
    QTimer m_timer;
    QElapsedTimer m_since;
};
