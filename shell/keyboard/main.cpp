// polaris-keyboard: an on-screen keyboard over any application. A layer surface at
// the bottom of the visible area that never takes the keyboard focus, so what
// wtype types lands in the application underneath. Running it again closes it.
#include "art.h"
#include "compositor.h"
#include "config.h"
#include "session.h"
#include "translator.h"
#include "typer.h"

#include <LayerShellQt/Window>

#include <QCommandLineParser>
#include <QGuiApplication>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickView>
#include <QScreen>
#include <QtQml/qqmlextensionplugin.h>

Q_IMPORT_QML_PLUGIN(PolarisKeyboardPlugin)

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    QGuiApplication::setApplicationName(QStringLiteral("polaris-keyboard"));
    QGuiApplication::setApplicationDisplayName(QStringLiteral("PolarisOS"));
    QGuiApplication::setApplicationVersion(QStringLiteral(POLARIS_VERSION));
    QGuiApplication::setDesktopFileName(QStringLiteral("polaris-keyboard"));

    QCommandLineParser args;
    args.setApplicationDescription(QStringLiteral(
        "PolarisOS on-screen keyboard for applications. Running it again closes it."));
    args.addHelpOption();
    args.addVersionOption();
    args.process(app);

    SingleInstance instance;
    if (!instance.claim(qEnvironmentVariable("XDG_RUNTIME_DIR")))
        return 0;

    Config config;
    Translator translator;
    const QString language = config.value("ui.language").toString();
    if (language != QLatin1String("en") && translator.loadJson(QStringLiteral(":/i18n/%1.json").arg(language)))
        QGuiApplication::installTranslator(&translator);

    Typer typer;
    CompositorClient compositor;
    ShellWatcher watcher(&compositor);

    QQuickView view;
    view.setTitle(QStringLiteral("PolarisOS keyboard"));
    view.setColor(Qt::transparent);
    view.setFlags(Qt::FramelessWindowHint | Qt::WindowDoesNotAcceptFocus);
    view.setResizeMode(QQuickView::SizeRootObjectToView);

    LayerShellQt::Window *layer = LayerShellQt::Window::get(&view);
    layer->setScope(QStringLiteral("polaris-keyboard"));
    layer->setLayer(LayerShellQt::Window::LayerTop);
    layer->setAnchors(LayerShellQt::Window::AnchorBottom);
    layer->setKeyboardInteractivity(LayerShellQt::Window::KeyboardInteractivityNone);
    layer->setActivateOnShow(false);
    layer->setExclusiveZone(0);
    layer->setCloseOnDismissed(true);

    // the screen is as large as the visible area and changes with the overscan
    auto resize = [&view, layer] {
        const QSize screen = view.screen()->size();
        const qreal u = qMax(0.1, qMin(screen.width() / 1280.0, screen.height() / 720.0));
        const QSize size(qMin(screen.width(), qRound(1040 * u)), qMin(screen.height(), qRound(344 * u)));
        view.rootContext()->setContextProperty(QStringLiteral("Unit"), u);
        layer->setMargins(QMargins(0, 0, 0, qRound(12 * u)));
        layer->setDesiredSize(size);
        view.resize(size);
    };
    QObject::connect(view.screen(), &QScreen::geometryChanged, &view, resize);

    view.engine()->addImageProvider(QStringLiteral("polaris"), new ArtProvider);
    view.rootContext()->setContextProperty(QStringLiteral("Cfg"), &config);
    view.rootContext()->setContextProperty(QStringLiteral("Typer"), &typer);
    resize();
    view.loadFromModule("PolarisKeyboard", "Keyboard");
    if (view.status() != QQuickView::Ready)
        return 1;

    // let what has been pressed arrive before leaving
    auto close = [&typer] {
        if (typer.busy())
            QObject::connect(&typer, &Typer::idle, qApp, &QCoreApplication::quit);
        else
            QCoreApplication::quit();
    };
    QObject::connect(view.rootObject(), SIGNAL(closeRequested()), qApp, SLOT(quit()), Qt::QueuedConnection);
    QObject::connect(&instance, &SingleInstance::closeRequested, &app, close);
    QObject::connect(&watcher, &ShellWatcher::leave, &app, close);
    compositor.start();
    view.show();
    return app.exec();
}
