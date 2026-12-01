#include "updater.h"

#include "process.h"

#include <QJsonDocument>
#include <QJsonObject>
#include <QStandardPaths>

static constexpr int startTimeoutMs = 60000;
static constexpr int appsTimeoutMs = 60 * 60000; // large downloads on slow lines

QString Updater::defaultProgram()
{
    return qEnvironmentVariable("POLARIS_UPDATE", QStringLiteral("polaris-update"));
}

Updater::Updater(const QString &program, QObject *parent) : QObject(parent)
{
    if (!program.isEmpty() && !QStandardPaths::findExecutable(program).isEmpty())
        m_program = program;
    m_timer.setInterval(700);
    connect(&m_timer, &QTimer::timeout, this, &Updater::refresh);
}

void Updater::refresh()
{
    if (m_program.isEmpty() || m_polling)
        return;
    m_polling = true;
    proc::run(this, m_program, {"status"}, [this](const proc::Result &r) {
        m_polling = false;
        if (r.ok())
            apply(r.out.toUtf8());
    });
}

void Updater::apply(const QByteArray &json)
{
    const QJsonObject o = QJsonDocument::fromJson(json).object();
    m_installed = o.value("installed").toBool();
    m_version = o.value("version").toString();
    const QString state = o.value("state").toString();
    const qint64 run = o.value("run").toInteger();
    const bool stale = m_state == QLatin1String("starting")
                       && (run == m_previous || state == QLatin1String("idle"));
    if (stale) {
        if (m_since.elapsed() > startTimeoutMs) {
            m_timer.stop();
            m_state = QStringLiteral("failed");
            m_message = tr("The update did not start.");
        }
    } else if (state == QLatin1String("running") || state == QLatin1String("done")
               || state == QLatin1String("failed")) {
        m_run = run;
        m_state = state;
        m_step = o.value("step").toString();
        m_percent = qBound(0, o.value("percent").toInt(), 100);
        m_message = o.value("message").toString();
        if (state == QLatin1String("running"))
            m_timer.start();
        else
            m_timer.stop();
    }
    emit changed();
}

void Updater::check()
{
    if (m_program.isEmpty() || m_checking)
        return;
    m_checking = true;
    m_checkError.clear();
    emit changed();
    proc::run(this, m_program, {"check"}, [this](const proc::Result &r) {
        m_checking = false;
        m_offer = r.ok() ? QJsonDocument::fromJson(r.out.toUtf8()).object().toVariantMap() : QVariantMap();
        m_checkError = r.ok() ? QString() : r.message();
        emit changed();
    }, 60000);
}

void Updater::start()
{
    if (m_program.isEmpty() || m_state == QLatin1String("starting") || m_state == QLatin1String("running"))
        return;
    m_previous = m_run;
    m_since.start();
    m_state = QStringLiteral("starting");
    m_step = QStringLiteral("check");
    m_percent = 0;
    m_message.clear();
    emit changed();
    proc::run(this, m_program, {"start"}, [this](const proc::Result &r) {
        if (!r.ok()) {
            m_state = QStringLiteral("failed");
            m_message = r.message();
            emit changed();
            return;
        }
        m_timer.start();
    });
}

void Updater::updateApps()
{
    if (m_program.isEmpty() || m_apps == QLatin1String("running"))
        return;
    m_apps = QStringLiteral("running");
    m_appsMessage.clear();
    emit changed();
    proc::run(this, m_program, {"apps"}, [this](const proc::Result &r) {
        m_apps = r.ok() ? QStringLiteral("done") : QStringLiteral("failed");
        m_appsMessage = r.ok() ? QString() : r.message();
        emit changed();
    }, appsTimeoutMs);
}
