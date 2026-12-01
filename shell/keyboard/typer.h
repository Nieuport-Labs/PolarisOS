// Types into the focused application with wtype: one process at a time, in order,
// with argument arrays only. Text goes through stdin, so nothing in it can ever
// be read as an option.
#pragma once
#include <QObject>
#include <QProcess>
#include <QQueue>
#include <QStringList>
#include <QTimer>

class Typer : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString error READ error NOTIFY errorChanged)
public:
    explicit Typer(const QString &program = defaultProgram(), QObject *parent = nullptr);
    ~Typer() override;
    static QString defaultProgram(); // $POLARIS_WTYPE or wtype

    Q_INVOKABLE void text(const QString &text);
    // BackSpace, Return, Tab, Left, Right, Up or Down; false for anything else
    Q_INVOKABLE bool key(const QString &name, bool shift = false);
    bool busy() const { return m_running || !m_queue.isEmpty(); }
    QString error() const { return m_error; }

signals:
    void errorChanged();
    void idle(); // everything queued has been typed (or has failed)

private:
    struct Job { QStringList arguments; QByteArray input; };
    void enqueue(const Job &job);
    void next();
    void done(bool ok);

    QString m_program, m_error;
    QProcess m_process;
    QTimer m_timeout;
    QQueue<Job> m_queue;
    bool m_running = false;
};
