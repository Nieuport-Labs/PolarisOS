// Runs external tools with argument arrays only; no shell is ever involved.
#pragma once
#include <QObject>
#include <QStringList>
#include <functional>

namespace proc {
struct Result {
    QString program;
    bool started = false;
    bool timedOut = false;
    int exitCode = -1;
    QString out;
    QString err;
    bool ok() const { return started && !timedOut && exitCode == 0; }
    QString message() const; // one readable sentence describing the failure
};
// timeoutMs 0 = no timeout. "input" is written to standard input, which is then
// closed: the way secrets reach a tool, never as arguments.
void run(QObject *context, const QString &program, const QStringList &args,
         std::function<void(const Result &)> done, int timeoutMs = 20000,
         const QByteArray &input = {},
         // gets the standard output as it arrives; Result::out then holds the rest only
         std::function<void(const QByteArray &)> output = {});
}
