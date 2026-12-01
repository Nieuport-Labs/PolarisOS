// When the keyboard should exist: only once (running it again closes it) and only
// as long as the user stays in the application.
#pragma once
#include <QLocalServer>
#include <QLockFile>
#include <QObject>
#include <memory>

class CompositorClient;

class SingleInstance : public QObject {
    Q_OBJECT
public:
    using QObject::QObject;
    // true: this is the only instance. false: another one was running and has been
    // asked to close, so this one has nothing to do.
    bool claim(const QString &runtimeDir);

signals:
    void closeRequested();

private:
    std::unique_ptr<QLockFile> m_lock;
    QLocalServer m_server;
};

// Emits leave() when the shell comes to the front.
class ShellWatcher : public QObject {
    Q_OBJECT
public:
    explicit ShellWatcher(CompositorClient *compositor, QObject *parent = nullptr);

signals:
    void leave();

private:
    int m_homeActive = -1; // unknown until the first window list
};
