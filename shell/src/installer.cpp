#include "installer.h"

#include "process.h"

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QStandardPaths>

static constexpr int startTimeoutMs = 60000;

QString Installer::defaultProgram()
{
    return qEnvironmentVariable("POLARIS_INSTALL", QStringLiteral("polaris-install"));
}

Installer::Installer(const QString &program, QObject *parent) : QObject(parent)
{
    if (!program.isEmpty() && !QStandardPaths::findExecutable(program).isEmpty())
        m_program = program;
    m_timer.setInterval(700);
    connect(&m_timer, &QTimer::timeout, this, &Installer::poll);
}

void Installer::refresh()
{
    if (m_program.isEmpty() || m_listing)
        return;
    m_listing = true;
    proc::run(this, m_program, {"disks", "--json"}, [this](const proc::Result &r) {
        m_listing = false;
        const QJsonObject o = QJsonDocument::fromJson(r.out.toUtf8()).object();
        m_available = r.ok() && o.value("live").toBool();
        m_disks = o.value("disks").toArray().toVariantList();
        m_problem = o.value("error").toString();
        emit disksChanged();
        // an installation may be running from before the interface was restarted
        if (m_available)
            poll();
    });
}

void Installer::start(const QString &diskId)
{
    if (m_program.isEmpty() || m_state == QLatin1String("starting") || m_state == QLatin1String("running"))
        return;
    m_previous = m_run;
    m_since.start();
    set(QStringLiteral("starting"), QStringLiteral("prepare"), 0, {});
    proc::run(this, m_program, {"start", diskId}, [this](const proc::Result &r) {
        if (!r.ok()) {
            set(QStringLiteral("failed"), QStringLiteral("start"), 0, r.message());
            refresh();
            return;
        }
        m_timer.start();
    });
}

void Installer::poll()
{
    if (m_polling)
        return;
    m_polling = true;
    proc::run(this, m_program, {"status"}, [this](const proc::Result &r) {
        m_polling = false;
        if (r.ok())
            apply(r.out.toUtf8());
    });
}

void Installer::apply(const QByteArray &json)
{
    const QJsonObject o = QJsonDocument::fromJson(json).object();
    const QString state = o.value("state").toString();
    const qint64 run = o.value("run").toInteger();
    if (m_state == QLatin1String("starting") && (run == m_previous || state == QLatin1String("idle"))) {
        if (m_since.elapsed() > startTimeoutMs) {
            m_timer.stop();
            set(QStringLiteral("failed"), QStringLiteral("start"), 0, tr("The installation did not start."));
        }
        return;
    }
    if (state != QLatin1String("running") && state != QLatin1String("done") && state != QLatin1String("failed"))
        return;
    m_run = run;
    if (state == QLatin1String("running"))
        m_timer.start();
    else
        m_timer.stop();
    set(state, o.value("step").toString(), qBound(0, o.value("percent").toInt(), 100),
        o.value("message").toString());
}

void Installer::set(const QString &state, const QString &step, int percent, const QString &message)
{
    if (state == m_state && step == m_step && percent == m_percent && message == m_message)
        return;
    m_state = state;
    m_step = step;
    m_percent = percent;
    m_message = message;
    emit progressChanged();
}
