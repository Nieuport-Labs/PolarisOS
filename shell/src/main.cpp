#include "context.h"
#include "screenshots.h"

#include <QCommandLineParser>
#include <QGuiApplication>
#include <QIcon>
#include <QQmlApplicationEngine>
#include <QQuickWindow>
#include <QScreen>
#include <QtQml/qqmlextensionplugin.h>

Q_IMPORT_QML_PLUGIN(PolarisPlugin)

int main(int argc, char **argv)
{
    // screenshots must not depend on a GPU
    for (int i = 1; i < argc; ++i)
        if (QByteArray(argv[i]).startsWith("--screenshots") && !qEnvironmentVariableIsSet("QT_QUICK_BACKEND"))
            qputenv("QT_QUICK_BACKEND", "software");

    QGuiApplication app(argc, argv);
    QGuiApplication::setApplicationName(QStringLiteral("polaris-shell"));
    QGuiApplication::setApplicationDisplayName(QStringLiteral("PolarisOS"));
    QGuiApplication::setApplicationVersion(QStringLiteral(POLARIS_VERSION));
    QGuiApplication::setDesktopFileName(QStringLiteral("polaris-shell")); // Wayland app_id
    QGuiApplication::setWindowIcon(QIcon(QStringLiteral(":/branding/icon.svg")));

    QCommandLineParser args;
    args.setApplicationDescription(QStringLiteral("PolarisOS home screen"));
    args.addHelpOption();
    args.addVersionOption();
    const QCommandLineOption windowed("windowed", "Run in a window (development).");
    const QCommandLineOption shots("screenshots", "Render the screens to PNG files and exit.", "directory");
    const QCommandLineOption sizes("sizes", "Screenshot sizes, e.g. 1920x1080,1500x800.", "list",
                                   "1920x1080,1500x800");
    const QCommandLineOption scenes("scenes", "Only these screenshot scenes.", "list");
    const QCommandLineOption greeter("greeter", "Show the login screen (run by greetd as the greeter).");
    args.addOptions({windowed, shots, sizes, scenes, greeter});
    args.process(app);

    Options options;
    options.greeter = args.isSet(greeter);
    Context context{options};
    if (const QScreen *screen = app.primaryScreen())
        context.display.setFallbackOutput(screen->geometry().size());

    QQmlApplicationEngine engine;
    if (!context.load(engine))
        return 1;
    auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().constFirst());
    if (!window)
        return 1;

    if (args.isSet(shots))
        return takeScreenshots(context, window, args.value(shots), args.value(sizes).split(','),
                               args.value(scenes).split(',', Qt::SkipEmptyParts));

    if (args.isSet(windowed))
        window->show();
    else
        window->showFullScreen();
    return app.exec();
}
