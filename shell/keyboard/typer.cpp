#include "typer.h"

#include <QProcessEnvironment>

static constexpr int MaxQueued = 256;
static constexpr int TimeoutMs = 5000;

Typer::Typer(const QString &program, QObject *parent) : QObject(parent), m_program(program)
{
    // wtype decodes its input according to the locale
    QProcessEnvironment environment = QProcessEnvironment::systemEnvironment();
    environment.insert(QStringLiteral("LC_ALL"), QStringLiteral("C.UTF-8"));
    m_process.setProcessEnvironment(environment);
    m_process.setStandardOutputFile(QProcess::nullDevice());
    m_process.setStandardErrorFile(QProcess::nullDevice());
    m_timeout.setSingleShot(true);
    m_timeout.setInterval(TimeoutMs);
    connect(&m_timeout, &QTimer::timeout, &m_process, &QProcess::kill);
    connect(&m_process, &QProcess::finished, this, [this](int code, QProcess::ExitStatus status) {
        done(status == QProcess::NormalExit && code == 0);
    });
    connect(&m_process, &QProcess::errorOccurred, this, [this](QProcess::ProcessError error) {
        if (error == QProcess::FailedToStart) // no finished() follows
            done(false);
    });
}

Typer::~Typer()
{
    m_process.disconnect(this);
    if (m_process.state() != QProcess::NotRunning) {
        m_process.kill();
        m_process.waitForFinished(500);
    }
}

QString Typer::defaultProgram()
{
    return qEnvironmentVariable("POLARIS_WTYPE", QStringLiteral("wtype"));
}

void Typer::text(const QString &text)
{
    if (!text.isEmpty())
        enqueue({{QStringLiteral("-")}, text.toUtf8()});
}

bool Typer::key(const QString &name, bool shift)
{
    static const QStringList known{"BackSpace", "Return", "Tab", "Left", "Right", "Up", "Down"};
    if (!known.contains(name))
        return false;
    QStringList arguments{QStringLiteral("-k"), name};
    if (shift)
        arguments = QStringList{"-M", "shift"} + arguments + QStringList{"-m", "shift"};
    enqueue({arguments, {}});
    return true;
}

void Typer::enqueue(const Job &job)
{
    if (m_queue.size() >= MaxQueued)
        return;
    m_queue.enqueue(job);
    next();
}

void Typer::next()
{
    if (m_running || m_queue.isEmpty())
        return;
    const Job job = m_queue.dequeue();
    m_running = true;
    m_timeout.start();
    m_process.start(m_program, job.arguments);
    if (m_running) { // not already failed
        m_process.write(job.input);
        m_process.closeWriteChannel();
    }
}

void Typer::done(bool ok)
{
    if (!m_running)
        return;
    m_running = false;
    m_timeout.stop();
    const QString error = ok ? QString() : tr("wtype is missing or failed, nothing was typed.");
    if (error != m_error) {
        m_error = error;
        emit errorChanged();
    }
    // not from inside the process signal: it may still be winding down
    QTimer::singleShot(0, this, [this] {
        next();
        if (!busy())
            emit idle();
    });
}
