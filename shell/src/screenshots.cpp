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
    QObject *shell = window->findChild<QObject *>(QStringLiteral("shell"));
    if (!shell)
        shell = window->contentItem()->findChild<QObject *>(QStringLiteral("shell"));
    if (!shell)
        return 3;
    window->show();

    QElapsedTimer clock;
    clock.start();
    while (!context.apps.loaded() && clock.elapsed() < 5000)
        wait(50);

    // name, layout, language
    struct Scene { const char *name; const char *layout; const char *language; };
    const QList<Scene> all{
        {"home", "kino", "cs"}, {"home", "panel", "cs"}, {"home-empty", "kino", "cs"},
        {"home-edit", "kino", "cs"}, {"apps", "kino", "cs"}, {"app-menu", "kino", "cs"},
        {"panel-games", "panel", "cs"},
        {"settings-picture", "kino", "cs"}, {"settings-wifi", "kino", "cs"},
        {"settings-bluetooth", "kino", "cs"}, {"settings-audio", "kino", "cs"},
        {"settings-browser", "kino", "cs"}, {"settings-remote", "kino", "cs"},
        {"settings-appearance", "panel", "cs"}, {"settings-language", "kino", "cs"},
        {"settings-experimental", "kino", "cs"}, {"settings-power", "kino", "cs"},
        {"settings-about", "kino", "cs"}, {"wizard", "kino", "cs"}, {"wizard-confirm", "kino", "cs"},
        {"store", "kino", "cs"}, {"store-detail", "kino", "cs"}, {"store-add", "kino", "cs"},
        {"keyboard", "kino", "cs"}, {"switcher", "kino", "cs"}, {"quick", "kino", "cs"},
        {"confirm", "panel", "cs"}, {"picker", "kino", "cs"}, {"welcome", "kino", "cs"},
        {"custom-wallpaper", "panel", "cs"}, {"home", "kino", "en"},
    };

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
            context.config.set("ui.layout", s.layout);
            context.config.set("ui.language", s.language);
            // a custom picture comes from the environment, so the test data stays outside the binary
            context.config.set("ui.wallpaperImage", name == QLatin1String("custom-wallpaper")
                                   ? qEnvironmentVariable("POLARIS_SHOT_WALLPAPER") : QString());
            QMetaObject::invokeMethod(shell, "showScene", Q_ARG(QVariant, name));
            wait(900);
            const QImage image = window->grabWindow();
            QString file = name;
            if (name == QLatin1String("home"))
                file += QStringLiteral("-%1").arg(s.layout);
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
