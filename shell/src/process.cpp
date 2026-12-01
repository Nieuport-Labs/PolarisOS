#include "process.h"

#include <QCoreApplication>
#include <QFileInfo>
#include <QPointer>
#include <QProcess>
#include <QProcessEnvironment>
#include <QTimer>

namespace proc {

QString Result::message() const
{
    const QString name = QFileInfo(program).fileName();
    if (!started)
        return QCoreApplication::translate("Process", "The program %1 is not available on this system.").arg(name);
    if (timedOut)
        return QCoreApplication::translate("Process", "The program %1 did not respond in time.").arg(name);
    const QString text = err.trimmed().isEmpty() ? out.trimmed() : err.trimmed();
    if (!text.isEmpty())
        return text.section(QLatin1Char('\n'), -1).left(300);
    return QCoreApplication::translate("Process", "The program %1 failed.").arg(name);
}

void run(QObject *context, const QString &program, const QStringList &args,
         std::function<void(const Result &)> done, int timeoutMs, const QByteArray &input,
         std::function<void(const QByteArray &)> output)
{
    auto *p = new QProcess(context);
    auto env = QProcessEnvironment::systemEnvironment();
    env.insert(QStringLiteral("LC_ALL"), QStringLiteral("C.UTF-8")); // parsers expect untranslated output
    p->setProcessEnvironment(env);
    if (input.isNull())
        p->setStandardInputFile(QProcess::nullDevice());

    // ~QProcess still reports "finished" while its context is being destroyed
    auto finish = [p, program, done, owner = QPointer<QObject>(context)](bool started) {
        if (!owner || p->property("reported").toBool())
            return;
        p->setProperty("reported", true);
        Result r;
        r.program = program;
        r.started = started;
        r.timedOut = p->property("timedOut").toBool();
        r.exitCode = p->exitStatus() == QProcess::NormalExit ? p->exitCode() : -1;
        r.out = QString::fromUtf8(p->readAllStandardOutput());
        r.err = QString::fromUtf8(p->readAllStandardError());
        p->deleteLater();
        if (done)
            done(r);
    };
    QObject::connect(p, &QProcess::finished, p, [finish] { finish(true); });
    QObject::connect(p, &QProcess::errorOccurred, p, [finish](QProcess::ProcessError e) {
        if (e == QProcess::FailedToStart)
            finish(false);
    }, Qt::QueuedConnection);
    if (timeoutMs > 0)
        QTimer::singleShot(timeoutMs, p, [p] {
            p->setProperty("timedOut", true);
            p->kill();
        });
    if (output)
        QObject::connect(p, &QProcess::readyReadStandardOutput, p,
                         [p, output] { output(p->readAllStandardOutput()); });
    p->start(program, args);
    if (!input.isNull()) {
        p->write(input);
        p->closeWriteChannel();
    }
}

} // namespace proc
