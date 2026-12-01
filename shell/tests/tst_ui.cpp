// Drives the real interface with key events against a fake compositor, a fake
// polaris-launch and fake system tools.
#include <QtTest>
#include <QQmlApplicationEngine>
#include <QQmlExpression>
#include <QQmlContext>
#include <QQuickItem>
#include <QQuickWindow>
#include <QtQml/qqmlextensionplugin.h>

#include "context.h"
#include "fakecompositor.h"

Q_IMPORT_QML_PLUGIN(PolarisPlugin)

static QStringList g_warnings;
static QtMessageHandler g_previous = nullptr;
static void collect(QtMsgType type, const QMessageLogContext &ctx, const QString &message)
{
    if (type != QtDebugMsg && type != QtInfoMsg && (message.contains(".qml") || message.contains("qrc:")))
        g_warnings << message;
    g_previous(type, ctx, message);
}

class TstUi : public QObject {
    Q_OBJECT

    std::unique_ptr<QTemporaryDir> m_dir;
    std::unique_ptr<FakeCompositor> m_fake;
    std::unique_ptr<Context> m_context;
    std::unique_ptr<QQmlApplicationEngine> m_engine;
    QQuickWindow *m_window = nullptr;
    QQuickItem *m_shell = nullptr;

    struct Setup {
        QString layout = "kino";
        QSize size{1280, 720};
        bool compositor = true;
        bool welcomed = true;
        QString wallpaperImage;
    };

    void start() { start(Setup{}); }
    void start(const Setup &s)
    {
        stop();
        m_dir = std::make_unique<QTemporaryDir>();
        const QString d = m_dir->path();
        qputenv("FAKE_POLARIS_STATE", (d + "/fake").toUtf8());
        if (s.welcomed) {
            QDir().mkpath(d + "/state");
            QFile f(d + "/state/shell-welcomed");
            QVERIFY(f.open(QIODevice::WriteOnly));
        }
        {
            Config config(d + "/config.json");
            config.set("ui.layout", s.layout);
            config.set("ui.wallpaperImage", s.wallpaperImage);
        }
        m_fake = std::make_unique<FakeCompositor>();
        m_fake->windows = {QJsonObject{{"id", 1}, {"app_id", "polaris-shell"}, {"home", true}},
                           QJsonObject{{"id", 2}, {"app_id", "polaris-netflix"}, {"title", "Netflix"}, {"home", false}}};
        if (s.compositor)
            QVERIFY(m_fake->listen(d + "/c.sock"));
        Options options;
        options.configPath = d + "/config.json";
        options.socketPath = d + "/c.sock";
        options.launcher = SOURCE_DIR "/dev/fake-polaris-launch";
        options.cacheDir = d + "/cache";
        options.stateDir = d + "/state";
        options.runtimeDir = d;
        m_context = std::make_unique<Context>(options);
        m_engine = std::make_unique<QQmlApplicationEngine>();
        QVERIFY(m_context->load(*m_engine));
        m_window = qobject_cast<QQuickWindow *>(m_engine->rootObjects().constFirst());
        QVERIFY(m_window);
        m_window->setMinimumSize({1, 1});
        m_window->resize(s.size);
        m_window->show();
        m_window->requestActivate();
        QVERIFY(QTest::qWaitForWindowExposed(m_window));
        m_shell = m_window->findChild<QQuickItem *>("shell");
        QVERIFY(m_shell);
        QTRY_VERIFY(m_context->apps.loaded());
        if (s.compositor)
            QTRY_VERIFY(m_context->compositor.windows().size() == 2);
        QTRY_COMPARE(m_shell->size(), QSizeF(s.size));
        if (s.welcomed)
            QTRY_COMPARE(focus(), s.layout == "kino" ? "hero:open" : "recent:netflix");
    }
    void stop()
    {
        m_engine.reset();
        m_context.reset();
        m_fake.reset();
        m_dir.reset();
        QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
    }

    QVariant js(const QString &code)
    {
        QQmlExpression e(qmlContext(m_shell), m_shell, code);
        bool undefined = false;
        const QVariant r = e.evaluate(&undefined);
        if (e.hasError())
            qWarning() << e.error().toString();
        return r;
    }
    QString focus()
    {
        auto *item = m_window->activeFocusItem();
        return item ? item->property("navId").toString() : QString();
    }
    QString screen() { return js("topName()").toString(); }
    void key(Qt::Key k, int times = 1)
    {
        while (times--) {
            QTest::keyClick(m_window, k);
            QCoreApplication::processEvents();
        }
    }
    void type(const QString &text)
    {
        for (const QChar c : text) {
            QKeyEvent press(QEvent::KeyPress, 0, Qt::NoModifier, QString(c));
            QCoreApplication::sendEvent(m_window, &press);
        }
    }
    // press arrows until the item is focused, like a user would
    bool walkTo(const QString &target, const QList<Qt::Key> &path)
    {
        for (const auto k : path) {
            if (focus() == target)
                return true;
            key(k);
        }
        return focus() == target;
    }
    QStringList navIds()
    {
        return js("topScreen().items().map(function (i) { return i.navId })").toStringList();
    }
    QString launchLog()
    {
        QFile f(m_dir->path() + "/fake/launch.log");
        return f.open(QIODevice::ReadOnly) ? QString::fromUtf8(f.readAll()) : QString();
    }
    QList<QQuickItem *> credits(QQuickItem *root)
    {
        QList<QQuickItem *> r;
        if (!root->isVisible())
            return r;
        if (root->objectName() == "credit")
            r << root;
        const auto children = root->childItems();
        for (auto *c : children)
            r << credits(c);
        return r;
    }

    // "" when the focused item (and its focus ring) is completely visible
    QString visibilityProblem()
    {
        QQuickItem *item = m_window->activeFocusItem();
        if (!item)
            return "no focus";
        const qreal u = qMin(m_window->width() / 1280.0, m_window->height() / 720.0);
        const QRectF box = item->mapRectToScene(QRectF(0, 0, item->width(), item->height()));
        // the focus ring reaches 6 units out of the (slightly enlarged) item
        const qreal scale = item->property("focusScale").toDouble();
        const qreal mx = box.width() * (scale - 1) / 2 + 6 * u * scale - 1.0;
        const qreal my = box.height() * (scale - 1) / 2 + 6 * u * scale - 1.0;
        const QRectF ring = box.adjusted(-mx, -my, mx, my);
        auto describe = [&](const char *what, const QRectF &a, const QRectF &b) {
            return QStringLiteral("%1: %2 item [%3,%4 %5x%6] bounds [%7,%8 %9x%10]").arg(what, focus())
                .arg(a.x()).arg(a.y()).arg(a.width()).arg(a.height()).arg(b.x()).arg(b.y()).arg(b.width()).arg(b.height());
        };
        const QRectF win(0, 0, m_window->width(), m_window->height());
        if (!win.contains(ring))
            return describe("outside window", ring, win);
        for (QQuickItem *p = item->parentItem(); p; p = p->parentItem()) {
            if (!p->clip())
                continue;
            const QRectF clip = p->mapRectToScene(QRectF(0, 0, p->width(), p->height()));
            if (!clip.adjusted(-0.5, -0.5, 0.5, 0.5).contains(ring))
                return describe("clipped", ring, clip);
        }
        const auto found = credits(m_window->contentItem());
        for (auto *c : found) {
            const QRectF r = c->mapRectToScene(QRectF(0, 0, c->width(), c->height()));
            if (r.intersects(box))
                return describe("under the credit", box, r);
        }
        return {};
    }

    void openScene(const QString &scene)
    {
        if (scene == "home") {
            js("goHome()");
        } else if (scene.startsWith("settings:")) {
            js(QStringLiteral("open('settings', { page: '%1' })").arg(scene.mid(9)));
        } else if (scene == "details") {
            js("open('details', { appId: 'steam' })");
        } else if (scene == "menu") {
            js("appMenu(Catalog.home[0], true)");
        } else if (scene == "keyboard") {
            js("input('Heslo', 'abc', { password: true }, function () {})");
        } else if (scene == "confirm") {
            js("powerAction('poweroff')");
        } else if (scene == "edit") {
            js("home.startEdit()");
        } else {
            js(QStringLiteral("open('%1')").arg(scene));
        }
        QTest::qWait(60);
        if (scene.startsWith("settings:"))
            QTRY_VERIFY(!m_context->system.wifi()["busy"].toBool() && !m_context->system.bluetooth()["busy"].toBool()
                        && !m_context->system.audio()["busy"].toBool());
        QTest::qWait(60);
    }

private slots:
    void initTestCase()
    {
        qputenv("PATH", QByteArray(SOURCE_DIR "/dev/fake-tools:") + qgetenv("PATH"));
        g_previous = qInstallMessageHandler(collect);
    }
    void cleanup()
    {
        stop();
        const QStringList w = g_warnings;
        g_warnings.clear();
        QVERIFY2(w.isEmpty(), qPrintable("QML warnings:\n" + w.join('\n')));
    }

    void kinoNavigation()
    {
        start();
        key(Qt::Key_Down);
        QCOMPARE(focus(), "home:netflix");
        key(Qt::Key_Right);
        QCOMPARE(focus(), "home:youtube");
        key(Qt::Key_Down);
        QCOMPARE(focus(), "recent:youtube");
        key(Qt::Key_Up);
        QCOMPARE(focus(), "home:youtube"); // the opposite arrow returns
        key(Qt::Key_Left);
        key(Qt::Key_Up);
        QVERIFY2(focus().startsWith("hero:"), qPrintable(focus()));
        key(Qt::Key_Up);
        QVERIFY2(focus().startsWith("nav:"), qPrintable(focus()));
        QVERIFY(walkTo("nav:store", {Qt::Key_Right, Qt::Key_Right, Qt::Key_Left, Qt::Key_Left, Qt::Key_Left}));
        key(Qt::Key_Return);
        QCOMPARE(screen(), "store");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(focus(), "nav:store");
        key(Qt::Key_Escape); // never leaves home, goes to the default item
        QCOMPARE(screen(), "home");
        QCOMPARE(focus(), "hero:open");
    }
    void launchingWithOk()
    {
        start();
        key(Qt::Key_Down);
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        QTRY_COMPARE(launchLog(), "youtube\n");
        // the launched application becomes the hero
        QTRY_COMPARE_WITH_TIMEOUT(m_context->apps.recent().first().toMap()["id"].toString(), "youtube", 8000);
        QTRY_COMPARE(focus(), "home:youtube");
    }
    void panelNavigation()
    {
        start({.layout = "panel"});
        key(Qt::Key_Left);
        QCOMPARE(focus(), "side:home"); // entering the side menu selects the current section
        key(Qt::Key_Down);
        QCOMPARE(focus(), "side:apps");
        key(Qt::Key_Down);
        QCOMPARE(focus(), "side:games");
        key(Qt::Key_Return);
        key(Qt::Key_Right);
        QTRY_VERIFY2(focus().startsWith("grid:") || focus() == "add", qPrintable(focus()));
        QVERIFY(navIds().contains("grid:steam"));
        QVERIFY(!navIds().contains("grid:netflix"));
        key(Qt::Key_Left, 8);
        QCOMPARE(focus(), "side:games");
        key(Qt::Key_Down, 8);
        QCOMPARE(focus(), "nav:power");
    }
    void layoutSwitchesLive()
    {
        start();
        m_context->config.set("ui.layout", "panel");
        QTRY_VERIFY(navIds().contains("side:home"));
        QTRY_VERIFY(!focus().isEmpty());
        key(Qt::Key_Down);
        QVERIFY(!focus().isEmpty());
    }

    void everythingReachableAndUnclipped_data()
    {
        QTest::addColumn<QString>("layout");
        QTest::addColumn<QSize>("size");
        QTest::addColumn<QString>("tiles");
        QTest::newRow("kino 640x360") << "kino" << QSize(640, 360) << "medium";
        QTest::newRow("kino 640x360 large") << "kino" << QSize(640, 360) << "large";
        QTest::newRow("kino 1500x800 large") << "kino" << QSize(1500, 800) << "large";
        QTest::newRow("kino 3840x2160") << "kino" << QSize(3840, 2160) << "small";
        QTest::newRow("kino narrow 1000x900") << "kino" << QSize(1000, 900) << "medium";
        QTest::newRow("kino wide 1900x700") << "kino" << QSize(1900, 700) << "medium";
        QTest::newRow("panel 640x360 large") << "panel" << QSize(640, 360) << "large";
        QTest::newRow("panel 1500x800") << "panel" << QSize(1500, 800) << "medium";
        QTest::newRow("panel 3840x2160") << "panel" << QSize(3840, 2160) << "large";
    }
    void everythingReachableAndUnclipped()
    {
        QFETCH(QString, layout);
        QFETCH(QSize, size);
        QFETCH(QString, tiles);
        start({.layout = layout, .size = size});
        m_context->config.set("ui.tileSize", tiles);
        QStringList scenes{"home", "edit", "menu", "apps", "store", "details", "addapp", "keyboard", "confirm",
                           "switcher", "quick", "picker", "welcome"};
        for (const char *page : {"picture", "wifi", "bluetooth", "audio", "browser", "remote", "appearance",
                                 "language", "experimental", "power", "about"})
            scenes << QStringLiteral("settings:%1").arg(page);
        QStringList problems;
        for (const QString &scene : std::as_const(scenes)) {
            js("goHome()");
            QTest::qWait(30);
            openScene(scene);
            const QStringList expected = navIds();
            QVERIFY2(!expected.isEmpty(), qPrintable(scene));
            QVERIFY2(!focus().isEmpty(), qPrintable(scene + ": nothing focused"));
            QSet<QString> unique(expected.begin(), expected.end());
            QVERIFY2(unique.size() == expected.size(), qPrintable(scene + ": duplicate navIds " + expected.join(',')));
            const QString page = scene.startsWith("settings:") ? scene.mid(9) : QString();
            QStringList queue{focus()};
            QSet<QString> seen{focus()};
            while (!queue.isEmpty()) {
                const QString from = queue.takeFirst();
                for (const auto k : {Qt::Key_Up, Qt::Key_Down, Qt::Key_Left, Qt::Key_Right}) {
                    if (!page.isEmpty())
                        js(QStringLiteral("topScreen().page = '%1'").arg(page));
                    js(QStringLiteral("(function () { var t = topScreen(); t.trail = null; t.focusNav('%1') })()").arg(from));
                    if (focus() != from)
                        continue;
                    if (k == Qt::Key_Up) { // check this item once
                        QString problem = "?";
                        for (int i = 0; i < 20 && !problem.isEmpty(); ++i) {
                            problem = visibilityProblem();
                            if (!problem.isEmpty())
                                QTest::qWait(25);
                        }
                        if (!problem.isEmpty())
                            problems << scene + " " + problem;
                    }
                    key(k);
                    const QString to = focus();
                    QVERIFY2(!to.isEmpty(), qPrintable(scene + ": focus lost after " + from));
                    if (expected.contains(to) && !seen.contains(to)) {
                        seen << to;
                        queue << to;
                    }
                }
            }
            QStringList missing;
            for (const auto &id : expected)
                if (!seen.contains(id))
                    missing << id;
            if (!missing.isEmpty())
                problems << scene + " unreachable: " + missing.join(", ");
            // exactly one credit on every screen
            const int count = credits(m_window->contentItem()).size();
            if (count != 1)
                problems << QStringLiteral("%1: %2 credits visible").arg(scene).arg(count);
        }
        QVERIFY2(problems.isEmpty(), qPrintable('\n' + problems.join('\n')));
    }

    void creditAlsoWithCustomWallpaper()
    {
        QTemporaryDir pictures;
        QImage image(64, 36, QImage::Format_RGB32);
        image.fill(Qt::white);
        QVERIFY(image.save(pictures.filePath("white.png")));
        start({.wallpaperImage = pictures.filePath("white.png")});
        for (const char *scene : {"home", "store", "settings:about", "settings:picture", "welcome", "quick"}) {
            openScene(scene);
            const auto found = credits(m_window->contentItem());
            QCOMPARE(found.size(), 1);
            QCOMPARE(found.first()->property("text").toString(), "Built with <3 by Nieuport Labs");
            const QRectF r = found.first()->mapRectToScene(found.first()->boundingRect());
            QVERIFY(r.width() > 150 && r.height() >= 20);
            QVERIFY(QRectF(0, 0, 1280, 720).contains(r));
            js("goHome()");
        }
    }

    void resizingKeepsFocusVisible()
    {
        start();
        key(Qt::Key_Down);
        key(Qt::Key_Right, 8);
        const QString before = focus();
        for (const QSize s : {QSize(700, 400), QSize(1800, 760), QSize(640, 360)}) {
            m_window->resize(s);
            QTRY_COMPARE(m_shell->size(), QSizeF(s));
            QTRY_VERIFY2(visibilityProblem().isEmpty(), qPrintable(visibilityProblem()));
            QCOMPARE(focus(), before);
        }
    }

    void keyboardWithArrowsAndPhysical()
    {
        start();
        js("input('Test', '', {}, null)");
        QCOMPARE(screen(), "keyboard");
        QCOMPARE(focus(), "key:1:0"); // q
        key(Qt::Key_Return);
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        QCOMPARE(js("topScreen().value").toString(), "qw");
        type("ab c");
        QCOMPARE(js("topScreen().value").toString(), "qwab c");
        key(Qt::Key_Backspace);
        QCOMPARE(js("topScreen().value").toString(), "qwab ");
        // after physical typing, Enter confirms
        js("topScreen().done = function (v) { Cfg.set('surround.image', '/typed/' + v) }");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QCOMPARE(m_context->config.value("surround.image").toString(), "/typed/qwab ");

        // arrows only: reach "Done"
        js("input('Test', 'x', {}, function (v) { Cfg.set('surround.image', '/done/' + v) })");
        key(Qt::Key_Down, 6);
        QVERIFY(walkTo("key:done", {Qt::Key_Right, Qt::Key_Right, Qt::Key_Right, Qt::Key_Right}));
        key(Qt::Key_Return);
        QCOMPARE(m_context->config.value("surround.image").toString(), "/done/x");

        js("input('Test', 'x', {}, function (v) { Cfg.set('surround.image', '/cancel') })");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
        QCOMPARE(m_context->config.value("surround.image").toString(), "/done/x");
    }

    void settingsOverscanByRemoteOnly()
    {
        start();
        key(Qt::Key_Up, 3);
        QVERIFY(walkTo("nav:settings", {Qt::Key_Right, Qt::Key_Right, Qt::Key_Right, Qt::Key_Right}));
        key(Qt::Key_Return);
        QCOMPARE(screen(), "settings");
        QCOMPARE(focus(), "cat:picture");
        key(Qt::Key_Return);
        QCOMPARE(focus(), "picture:wizard");
        key(Qt::Key_Down);
        QVERIFY2(focus().startsWith("overscan:top"), qPrintable(focus()));
        QVERIFY(walkTo("overscan:top:++", {Qt::Key_Right, Qt::Key_Right, Qt::Key_Right, Qt::Key_Right}));
        key(Qt::Key_Return, 2);
        key(Qt::Key_Left);
        key(Qt::Key_Return);
        QTRY_COMPARE(m_fake->overscan["top"].toInt(), 21);
        QCOMPARE(m_context->config.value("overscan.top").toInt(), 21);
        key(Qt::Key_Escape);
        QCOMPARE(focus(), "cat:picture"); // first back: category list
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
    }

    void wizardAdjustsAndReverts()
    {
        start();
        js("open('wizard')");
        QTRY_VERIFY(m_fake->calibration);
        QCOMPARE(focus(), "wizard:next");
        key(Qt::Key_Return);
        key(Qt::Key_Down, 3);
        key(Qt::Key_Right);
        QCOMPARE(m_context->config.value("overscan.top").toInt(), 13);
        key(Qt::Key_Return);
        key(Qt::Key_Left, 2); // right edge moves inwards
        QCOMPARE(m_context->config.value("overscan.right").toInt(), 8);
        key(Qt::Key_Escape);
        QTRY_COMPARE(m_context->config.value("overscan.top").toInt(), 0);
        QCOMPARE(m_context->config.value("overscan.right").toInt(), 0);
        QTRY_VERIFY(!m_fake->calibration);

        js("open('wizard')");
        key(Qt::Key_Return);
        key(Qt::Key_Down);
        key(Qt::Key_Return, 4);
        QCOMPARE(focus(), "wizard:keep");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QTest::qWait(100);
        QCOMPARE(m_context->config.value("overscan.top").toInt(), 4);
        QVERIFY(!m_fake->calibration);

        // nobody confirms: the countdown restores the previous picture
        js("open('wizard')");
        key(Qt::Key_Return);
        key(Qt::Key_Down);
        key(Qt::Key_Return, 4);
        js("topScreen().seconds = 1");
        QTRY_COMPARE_WITH_TIMEOUT(screen(), "home", 3000);
        QTRY_COMPARE(m_context->config.value("overscan.top").toInt(), 4);
    }

    void editAndMoveWithHeldOk()
    {
        start();
        key(Qt::Key_Down);
        QTest::keyPress(m_window, Qt::Key_Return);
        QTest::qWait(750);
        QTest::keyRelease(m_window, Qt::Key_Return);
        QCOMPARE(screen(), "menu");
        QVERIFY(launchLog().isEmpty());
        key(Qt::Key_Down); // Open, Close application (it is running), Move
        key(Qt::Key_Down);
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(js("home.movingId").toString(), "netflix");
        QTRY_COMPARE(focus(), "home:netflix");
        key(Qt::Key_Right, 2);
        QTRY_COMPARE(m_context->config.value("ui.favorites").toStringList().indexOf("netflix"), 2);
        QTRY_COMPARE(focus(), "home:netflix");
        key(Qt::Key_Return);
        QCOMPARE(js("home.movingId").toString(), "");
        key(Qt::Key_Escape);
        QCOMPARE(js("home.editing").toBool(), false);
        QVERIFY(launchLog().isEmpty());
    }

    void confirmDefaultsToCancel()
    {
        start();
        js("powerAction('poweroff')");
        QCOMPARE(focus(), "confirm:cancel");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QTest::qWait(150);
        QVERIFY(!QFile::exists(m_dir->path() + "/fake/systemctl.log"));
        js("powerAction('poweroff')");
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        QTRY_VERIFY(QFile::exists(m_dir->path() + "/fake/systemctl.log"));
    }

    void compositorHomeAndMenu()
    {
        start();
        js("open('settings')");
        js("open('wizard')");
        m_fake->event({{"event", "home"}});
        QTRY_COMPARE(screen(), "home");
        QTRY_VERIFY(!m_fake->calibration);
        QTRY_COMPARE(focus(), "hero:open");
        m_fake->event({{"event", "menu"}});
        QTRY_COMPARE(screen(), "quick");
        QCOMPARE(focus(), "quick:home");
        m_fake->event({{"event", "menu"}});
        QTRY_COMPARE(screen(), "home");
        key(Qt::Key_Menu);
        QCOMPARE(screen(), "quick");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
    }

    void switcherActivatesAndCloses()
    {
        start();
        js("open('switcher')");
        QCOMPARE(focus(), "window:2");
        key(Qt::Key_Return);
        QTRY_VERIFY(m_fake->commands().contains("activate"));
        js("open('switcher')");
        key(Qt::Key_Down);
        QCOMPARE(focus(), "close:2");
        key(Qt::Key_Return);
        QTRY_VERIFY(m_fake->commands().contains("close"));
    }

private:
    QPoint pointOf(const QString &navId)
    {
        QQuickItem *item = nullptr;
        std::function<void(QQuickItem *)> search = [&](QQuickItem *root) {
            if (root->isVisible() && root->property("navId").toString() == navId)
                item = root;
            const auto children = root->childItems();
            for (auto *c : children)
                search(c);
        };
        search(m_window->contentItem());
        if (!item) {
            qWarning() << "not on screen:" << navId;
            return {-1, -1};
        }
        return item->mapToScene(QPointF(item->width() / 2, item->height() / 2)).toPoint();
    }
    void click(const QString &navId)
    {
        QTest::qWait(250); // layout and focus animations
        const QPoint p = pointOf(navId);
        QVERIFY2(p.x() >= 0, qPrintable(navId));
        QTest::mouseMove(m_window, p - QPoint(2, 2));
        QTest::mouseMove(m_window, p);
        QTest::mouseClick(m_window, Qt::LeftButton, Qt::NoModifier, p);
        QCoreApplication::processEvents();
    }
    QJsonObject lastRequest(const QString &cmd)
    {
        for (auto it = m_fake->requests.crbegin(); it != m_fake->requests.crend(); ++it)
            if (it->value("cmd").toString() == cmd)
                return *it;
        return {};
    }
    // the compositor switched to the shell because the pointer rested in the corner
    void hotCornerFrom(int window)
    {
        QJsonArray windows = m_fake->windows;
        QJsonObject home = windows.at(0).toObject();
        home["active"] = true;
        windows[0] = home;
        m_fake->event({{"event", "windows"}, {"windows", windows}});
        m_fake->event({{"event", "overview"}, {"from", window ? QJsonValue(window) : QJsonValue()}});
    }
    void fakeKeyboard()
    {
        const QString program = m_dir->path() + "/keyboard";
        QFile script(program);
        QVERIFY(script.open(QIODevice::WriteOnly));
        script.write("#!/bin/sh\necho started >> \"$0.log\"\n");
        script.setPermissions(QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner);
        qputenv("POLARIS_KEYBOARD", program.toUtf8());
    }
    int keyboardStarts()
    {
        QFile f(m_dir->path() + "/keyboard.log");
        return f.open(QIODevice::ReadOnly) ? f.readAll().count('\n') : 0;
    }

private slots:
    void overviewFromTheHotCornerWithArrows()
    {
        start();
        js("open('settings')");
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        QCOMPARE(js("stack.length").toInt(), 1);
        QTRY_COMPARE(focus(), "window:2");
        const QStringList ids = navIds();
        for (const char *id : {"close:2", "overview:home", "overview:keyboard", "overview:back"})
            QVERIFY2(ids.contains(id), id);
        // a second trigger changes nothing
        hotCornerFrom(0);
        QTest::qWait(80);
        QCOMPARE(js("stack.length").toInt(), 1);
        // Escape goes back to the application
        m_fake->requests.clear();
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        QVERIFY(walkTo("overview:home", {Qt::Key_Down, Qt::Key_Down, Qt::Key_Left, Qt::Key_Left}));
        m_fake->requests.clear();
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QTest::qWait(60);
        QVERIFY(!m_fake->commands().contains("activate"));
    }

    void overviewFromTheShellJustCloses()
    {
        start();
        js("open('settings')");
        hotCornerFrom(0);
        QTRY_COMPARE(screen(), "switcher");
        m_fake->requests.clear();
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "settings");
        QTest::qWait(60);
        QVERIFY(!m_fake->commands().contains("activate"));
    }

    void overviewWithTheMouseAlone()
    {
        start();
        fakeKeyboard();
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        click("window:2");
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        click("close:2");
        QTRY_COMPARE(lastRequest("close").value("id").toInt(), 2);
        m_fake->requests.clear();
        click("overview:back");
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        m_fake->requests.clear();
        click("page:back");
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        m_fake->requests.clear();
        click("overview:keyboard");
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        QTRY_COMPARE(keyboardStarts(), 1);
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        click("overview:home");
        QCOMPARE(screen(), "home");
        qunsetenv("POLARIS_KEYBOARD");
    }

    void keyboardFromTheQuickPanel()
    {
        start();
        fakeKeyboard();
        m_fake->event({{"event", "menu"}});
        QTRY_COMPARE(screen(), "quick");
        QVERIFY(walkTo("quick:keyboard", {Qt::Key_Down, Qt::Key_Down, Qt::Key_Down}));
        m_fake->requests.clear();
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        QTRY_COMPARE(keyboardStarts(), 1);
        // not installed: stay in the shell and say so
        qputenv("POLARIS_KEYBOARD", "/nonexistent/keyboard");
        js("open('quick')");
        m_fake->requests.clear();
        js("openKeyboard()");
        QCOMPARE(screen(), "quick");
        // nothing to type into
        fakeKeyboard();
        m_fake->event({{"event", "windows"}, {"windows", QJsonArray{m_fake->windows.at(0)}}});
        QTRY_COMPARE(m_context->compositor.lastApp(), 0);
        js("openKeyboard()");
        QCOMPARE(screen(), "quick");
        js("goHome()");
        js("open('switcher')");
        QVERIFY(!navIds().contains("overview:keyboard"));
        QVERIFY(!navIds().contains("overview:back"));
        QTest::qWait(100);
        QCOMPARE(keyboardStarts(), 1);
        QVERIFY(!m_fake->commands().contains("activate"));
        qunsetenv("POLARIS_KEYBOARD");
    }

    void hotCornerSetting()
    {
        start();
        QTRY_COMPARE(lastRequest("set_hot_corner").value("corner").toString(), "top-left");
        js("open('settings', { page: 'remote' })");
        QVERIFY(navIds().contains("hotcorner:top-right"));
        click("hotcorner:top-right");
        QCOMPARE(m_context->config.value("ui.hotCorner").toString(), "top-right");
        QTRY_COMPARE(lastRequest("set_hot_corner").value("corner").toString(), "top-right");
        click("hotcorner:off");
        QTRY_COMPARE(lastRequest("set_hot_corner").value("corner").toString(), "off");
        // other settings do not repeat it
        m_fake->requests.clear();
        m_context->config.set("ui.tileSize", "large");
        QTest::qWait(60);
        QVERIFY(!m_fake->commands().contains("set_hot_corner"));
    }

    void storeAddsOwnApplication()
    {
        start();
        js("open('store')");
        QVERIFY(walkTo("store:add", {Qt::Key_Up, Qt::Key_Right, Qt::Key_Right, Qt::Key_Right, Qt::Key_Right, Qt::Key_Left, Qt::Key_Left}));
        key(Qt::Key_Return);
        QCOMPARE(screen(), "addapp");
        QCOMPARE(focus(), "add:name");
        key(Qt::Key_Return);
        type("Moje TV");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "addapp");
        key(Qt::Key_Down);
        key(Qt::Key_Return);
        type("tv.example.org");
        key(Qt::Key_Return);
        key(Qt::Key_Down, 2);
        QVERIFY(walkTo("add:save", {Qt::Key_Right, Qt::Key_Right}));
        key(Qt::Key_Return);
        QCOMPARE(screen(), "store");
        QTRY_VERIFY(m_context->apps.isOnHome("custom-moje-tv"));
        QCOMPARE(m_context->apps.app("custom-moje-tv")["web"].toMap()["url"].toString(), "https://tv.example.org");
    }

    void storeInstallsFlatpak()
    {
        start();
        js("open('store')");
        js("open('details', { appId: 'steam' })");
        QCOMPARE(focus(), "detail:install");
        key(Qt::Key_Return);
        QTRY_VERIFY(m_context->apps.app("steam")["installed"].toBool());
        QTRY_VERIFY(navIds().contains("detail:uninstall"));
        QTRY_VERIFY(!focus().isEmpty());
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "store");
    }

    void selfHostedAppAsksForItsServer()
    {
        start();
        js("launch(Catalog.app('owncloud-tv'))");
        QCOMPARE(screen(), "details");
        QCOMPARE(focus(), "detail:url");
        QVERIFY(!navIds().contains("detail:open"));
        key(Qt::Key_Return);
        type("192.168.1.20:8096");
        key(Qt::Key_Return);
        QTRY_VERIFY(!m_context->apps.app("owncloud-tv")["needsSetup"].toBool());
        QVERIFY(m_context->apps.app("owncloud-tv")["web"].toMap()["url"].toString().endsWith("192.168.1.20:8096"));
        QTRY_VERIFY(navIds().contains("detail:open"));
    }

    void languageSwitchesLive()
    {
        start();
        QCOMPARE(js("qsTr('Settings')").toString(), QStringLiteral("Nastavení"));
        m_context->config.set("ui.language", "en");
        QCOMPARE(js("qsTr('Settings')").toString(), "Settings");
        QVERIFY(!focus().isEmpty());
    }

    void withoutCompositor()
    {
        start({.compositor = false});
        js("open('settings', { page: 'picture' })");
        QVERIFY(!navIds().contains("picture:calibration"));
        key(Qt::Key_Return);
        key(Qt::Key_Down);
        QVERIFY(walkTo("overscan:top:++", {Qt::Key_Right, Qt::Key_Right, Qt::Key_Right, Qt::Key_Right}));
        key(Qt::Key_Return);
        QCOMPARE(m_context->config.value("overscan.top").toInt(), 10);
        js("goHome()");
        js("open('switcher')");
        QCOMPARE(focus(), "page:back");
    }

    void firstStartShowsWelcomeOnce()
    {
        start({.welcomed = false});
        QTRY_COMPARE(screen(), "welcome");
        QCOMPARE(focus(), "welcome:start");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        QTRY_VERIFY(m_context->platform.welcomed());
        QTRY_COMPARE(focus(), "hero:open");
    }

    void mouseWorks()
    {
        start();
        key(Qt::Key_Down);
        QQuickItem *tile = m_window->activeFocusItem();
        key(Qt::Key_Up);
        QTest::qWait(250);
        const QPoint centre = tile->mapToScene(QPointF(tile->width() / 2, tile->height() / 2)).toPoint();
        QTest::mouseMove(m_window, centre - QPoint(3, 3));
        QTest::mouseMove(m_window, centre);
        QTRY_COMPARE(focus(), "home:netflix");
        QTest::mouseClick(m_window, Qt::LeftButton, Qt::NoModifier, centre);
        QTRY_COMPARE(launchLog(), "netflix\n");
    }
};

QTEST_MAIN(TstUi)
#include "tst_ui.moc"
