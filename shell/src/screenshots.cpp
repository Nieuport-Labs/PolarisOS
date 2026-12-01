#include "screenshots.h"

#include "context.h"

#include <QDir>
#include <QElapsedTimer>
#include <QEventLoop>
#include <QImage>
#include <QQuickItem>
#include <QQuickWindow>
#include <QTextStream>
#include <QTimer>

static void wait(int ms)
{
    QEventLoop loop;
    QTimer::singleShot(ms, &loop, &QEventLoop::quit);
    loop.exec();
}

int takeScreenshots(Context &context, QQuickWindow *window, const QString &dir,
                    const QStringList &sizes, const QStringList &only)
{
    QTextStream out(stdout);
    if (!QDir().mkpath(dir))
        return 2;
    const bool greeter = context.platform.greeter();
    const QString root = greeter ? QStringLiteral("greeter") : QStringLiteral("shell");
    QElapsedTimer clock;
    clock.start();
    QObject *shell = nullptr;
    while (!shell && clock.elapsed() < 5000) {
        shell = window->findChild<QObject *>(root);
        if (!shell)
            shell = window->contentItem()->findChild<QObject *>(root);
        wait(20);
    }
    if (!shell)
        return 3;
    window->show();

    // wait for the tools behind the interface (fakes in development) to answer
    while ((!context.accounts.loaded() || (!greeter && !context.apps.loaded())) && clock.elapsed() < 8000)
        wait(50);
    wait(700);

    // name, language
    struct Scene { const char *name; const char *language; };
    const QList<Scene> session{
        {"home", "cs"}, {"home-rows", "cs"}, {"home-scrolled", "cs"}, {"home-apps", "cs"}, {"home-lastused", "cs"},
        {"home-empty", "cs"}, {"home-edit", "cs"}, {"side", "cs"}, {"account", "cs"}, {"media-details", "cs"},
        {"media-add", "cs"}, {"plex-link", "cs"}, {"apps", "cs"}, {"app-menu", "cs"},
        {"settings-picture", "cs"}, {"settings-accounts", "cs"}, {"settings-wifi", "cs"},
        {"settings-bluetooth", "cs"}, {"settings-audio", "cs"}, {"settings-browser", "cs"},
        {"settings-media", "cs"}, {"settings-remote", "cs"}, {"settings-appearance", "cs"},
        {"settings-system", "cs"}, {"wizard", "cs"}, {"wizard-confirm", "cs"},
        {"store", "cs"}, {"store-detail", "cs"}, {"store-add", "cs"}, {"keyboard", "cs"}, {"switcher", "cs"},
        {"quick", "cs"}, {"confirm", "cs"}, {"picker", "cs"}, {"pin", "cs"}, {"account-form", "cs"},
        {"setup-apps", "cs"}, {"setup-browser", "cs"}, {"setup-controls", "cs"}, {"setup-media", "cs"},
        {"setup-done", "cs"}, {"custom-wallpaper", "cs"}, {"home", "en"}, {"settings-accounts", "en"},
    };
    const QList<Scene> login{
        {"login", "cs"}, {"login-pin", "cs"}, {"login-locked", "cs"}, {"login-sessions", "cs"},
        {"login-add", "cs"}, {"login-admin", "cs"}, {"wizard-language", "cs"}, {"wizard-picture", "cs"},
        {"wizard-network", "cs"}, {"wizard-account", "cs"}, {"login", "en"},
    };
    const QList<Scene> &all = greeter ? login : session;

    int failures = 0;
    for (const QString &size : sizes) {
        const int w = size.section('x', 0, 0).toInt(), h = size.section('x', 1, 1).toInt();
        if (w < 1 || h < 1)
            return 2;
        window->setMinimumSize(QSize(1, 1));
        window->resize(w, h);
        wait(250);
        for (const Scene &s : all) {
            QString name = QString::fromLatin1(s.name);
            if (!only.isEmpty() && !only.contains(name))
                continue;
            context.config.set("ui.language", s.language);
            // a custom picture comes from the environment, so the test data stays outside the binary
            context.config.set("ui.wallpaperImage", name == QLatin1String("custom-wallpaper")
                                   ? qEnvironmentVariable("POLARIS_SHOT_WALLPAPER") : QString());
            QMetaObject::invokeMethod(shell, "showScene", Q_ARG(QVariant, name));
            wait(1300);
            const QImage image = window->grabWindow();
            QString file = name;
            if (QString::fromLatin1(s.language) != QLatin1String("cs"))
                file += QStringLiteral("-%1").arg(s.language);
            const QString path = QStringLiteral("%1/%2-%3.png").arg(dir, file, size);
            if (image.isNull() || !image.save(path)) {
                out << "FAILED " << path << Qt::endl;
                ++failures;
            } else {
                out << path << " " << image.width() << "x" << image.height() << Qt::endl;
            }
        }
    }
    return failures ? 1 : 0;
}
