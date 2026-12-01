#include "context.h"

#include "art.h"

#include <QCoreApplication>
#include <QDir>
#include <QQmlApplicationEngine>
#include <QQmlContext>

static QString xdgDir(const QString &given, const char *variable, const char *fallback)
{
    if (!given.isEmpty())
        return given;
    QString base = qEnvironmentVariable(variable);
    if (base.isEmpty())
        base = QDir::homePath() + QLatin1String(fallback);
    return base + QStringLiteral("/polaris");
}

Context::Context(const Options &o, QObject *parent)
    : QObject(parent),
      config(o.configPath),
      compositor(o.socketPath),
      accounts(o.accounts),
      media(o.greeter ? QString() : o.mediaProgram),
      display(&config, &compositor, xdgDir(o.cacheDir, "XDG_CACHE_HOME", "/.cache")),
      apps(&config, o.launcher),
      platform(o.runtimeDir, xdgDir(o.stateDir, "XDG_STATE_HOME", "/.local/state"), o.greeter),
      installer(o.greeter ? QString() : o.installProgram),
      updater(o.greeter ? QString() : o.updateProgram),
      m_greeter(o.greeter)
{
    connect(&config, &Config::changed, this, &Context::applyLanguage);
    connect(&config, &Config::changed, this, &Context::applyHotCorner);
    connect(&compositor, &CompositorClient::connectedChanged, this, &Context::applyHotCorner);
    connect(&display, &PictureControl::deviceLanguageChanged, this, &Context::applyDeviceLanguage);
    display.setDevice(&accounts, o.devicePath);
    QCoreApplication::instance()->installEventFilter(&pointer);
}

// The user's own choice wins in a session; the login screen follows the device.
void Context::applyDeviceLanguage()
{
    const QString language = display.deviceLanguage();
    if (m_greeter && !language.isEmpty() && config.value("ui.language").toString() != language)
        config.set("ui.language", language);
    config.setFallback("ui.language", language.isEmpty() ? QVariant() : QVariant(language));
}

void Context::applyHotCorner()
{
    if (!compositor.connected()) {
        m_hotCorner.clear();
        return;
    }
    // there is nothing to leave on the login screen
    const QString corner = m_greeter ? QStringLiteral("off") : config.value("ui.hotCorner").toString();
    if (corner == m_hotCorner)
        return;
    m_hotCorner = corner;
    compositor.request({{"cmd", "set_hot_corner"}, {"corner", corner}});
}

void Context::applyLanguage()
{
    const QString language = config.value("ui.language").toString();
    if (language == m_language)
        return;
    m_language = language;
    QCoreApplication::removeTranslator(&m_translator);
    if (language != QLatin1String("en") && m_translator.loadJson(QStringLiteral(":/i18n/%1.json").arg(language)))
        QCoreApplication::installTranslator(&m_translator);
    if (m_engine)
        m_engine->retranslate();
}

bool Context::load(QQmlApplicationEngine &engine)
{
    applyLanguage();
    m_engine = &engine;
    engine.addImageProvider(QStringLiteral("polaris"), new ArtProvider);
    QQmlContext *root = engine.rootContext();
    root->setContextProperty(QStringLiteral("Cfg"), &config);
    root->setContextProperty(QStringLiteral("Comp"), &compositor);
    root->setContextProperty(QStringLiteral("Picture"), &display);
    root->setContextProperty(QStringLiteral("Catalog"), &apps);
    root->setContextProperty(QStringLiteral("Sys"), &system);
    root->setContextProperty(QStringLiteral("Host"), &platform);
    root->setContextProperty(QStringLiteral("Accounts"), &accounts);
    root->setContextProperty(QStringLiteral("Media"), &media);
    root->setContextProperty(QStringLiteral("PointerState"), &pointer);
    root->setContextProperty(QStringLiteral("Installer"), &installer);
    root->setContextProperty(QStringLiteral("Updates"), &updater);
    engine.loadFromModule("Polaris", "Main");
    if (engine.rootObjects().isEmpty())
        return false;
    compositor.start();
    if (!m_greeter)
        apps.refresh();
    accounts.refresh();
    installer.refresh();
    updater.refresh();
    return true;
}
