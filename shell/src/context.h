// Owns the back-end objects and hands them to the QML engine.
#pragma once
#include "apps.h"
#include "compositor.h"
#include "config.h"
#include "display.h"
#include "platform.h"
#include "system.h"
#include "translator.h"

class QQmlApplicationEngine;

struct Options {
    QString configPath = Config::defaultPath();
    QString socketPath = CompositorClient::defaultSocketPath();
    QString launcher = Apps::defaultLauncher();
    QString cacheDir;   // default: $XDG_CACHE_HOME/polaris
    QString stateDir;   // default: $XDG_STATE_HOME/polaris
    QString runtimeDir = qEnvironmentVariable("XDG_RUNTIME_DIR");
};

class Context : public QObject {
    Q_OBJECT
public:
    explicit Context(const Options &options, QObject *parent = nullptr);
    // installs context properties and loads Main.qml; false if the UI failed to load
    bool load(QQmlApplicationEngine &engine);

    Config config;
    CompositorClient compositor;
    PictureControl display;
    Apps apps;
    System system;
    Platform platform;

private:
    void applyLanguage();
    void applyHotCorner();
    QString m_hotCorner; // last value sent to the connected compositor
    Translator m_translator;
    QString m_language;
    QQmlApplicationEngine *m_engine = nullptr;
};
