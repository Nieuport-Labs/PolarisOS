// Drives the real interface with key events against a fake compositor, a fake
// polaris-launch and fake system tools.
#include <QtTest>
#include <QJsonDocument>
#include <QProcess>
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
    std::unique_ptr<QProcess> m_accounts;
    std::unique_ptr<Context> m_context;
    std::unique_ptr<QQmlApplicationEngine> m_engine;
    QQuickWindow *m_window = nullptr;
    QQuickItem *m_shell = nullptr;

    struct Setup {
        QSize size{1280, 720};
        bool compositor = true;
        bool welcomed = true;
        QString wallpaperImage;
        bool media = false;             // a signed in server with unfinished titles
        QString accounts;               // "" = no account service, else the caller: greeter or an id
        QString seed = "family";
        bool greeter = false;
        bool live = false;              // the live system, which can install
        bool installed = false;         // an installed system, which can be updated
    };

    void start() { start(Setup{}); }
    void start(const Setup &s)
    {
        stop();
        m_dir = std::make_unique<QTemporaryDir>();
        const QString d = m_dir->path();
        qputenv("FAKE_POLARIS_STATE", (d + "/fake").toUtf8());
        qputenv("FAKE_MEDIA_STATE", (d + "/media").toUtf8());
        qputenv("FAKE_INSTALL_STATE", (d + "/install").toUtf8());
        qputenv("FAKE_INSTALL", s.live ? "1" : "0");
        qputenv("FAKE_UPDATE_STATE", (d + "/update").toUtf8());
        qputenv("FAKE_UPDATE", s.installed ? "1" : "0");
        if (s.media)
            qputenv("FAKE_MEDIA_ITEMS", "1");
        else
            qunsetenv("FAKE_MEDIA_ITEMS");
        if (s.welcomed) {
            QDir().mkpath(d + "/state");
            QFile f(d + "/state/shell-welcomed");
            QVERIFY(f.open(QIODevice::WriteOnly));
        }
        {
            Config config(d + "/config.json");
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
        options.greeter = s.greeter;
        options.mediaProgram = SOURCE_DIR "/dev/fake-polaris-media";
        options.installProgram = SOURCE_DIR "/dev/fake-polaris-install";
        options.updateProgram = SOURCE_DIR "/dev/fake-polaris-update";
        options.accounts = {"/nonexistent/polaris-accounts", "/nonexistent/polaris-greet", "polaris-session-ctl"};
        options.devicePath = d + "/device.json";
        if (!s.accounts.isEmpty()) {
            // the real account service code behind a socket, with made up Linux users
            m_accounts = std::make_unique<QProcess>();
            m_accounts->setProcessChannelMode(QProcess::ForwardedErrorChannel);
            m_accounts->start("python3", {SOURCE_DIR "/dev/fake-accounts.py", d + "/accounts",
                                          "--seed", s.seed, "--as", s.accounts});
            QVERIFY(m_accounts->waitForReadyRead(20000));
            QCOMPARE(m_accounts->readLine().trimmed(), "ready");
            qputenv("POLARIS_ACCOUNTS_SOCKET", (d + "/accounts/accounts.sock").toUtf8());
            qputenv("GREETD_SOCK", (d + "/accounts/greetd.sock").toUtf8());
            options.accounts.accounts = SOURCE_DIR "/../accounts/bin/polaris-accounts";
            options.accounts.greet = SOURCE_DIR "/../accounts/bin/polaris-greet";
            options.devicePath = d + "/accounts/state/device.json";
        }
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
        m_shell = nullptr;
        QTRY_VERIFY((m_shell = m_window->findChild<QQuickItem *>(s.greeter ? "greeter" : "shell")));
        if (!s.accounts.isEmpty())
            QTRY_VERIFY_WITH_TIMEOUT(m_context->accounts.loaded(), 15000);
        QTRY_COMPARE(m_shell->size(), QSizeF(s.size));
        if (s.greeter)
            return;
        QTRY_VERIFY_WITH_TIMEOUT(m_context->apps.loaded(), 15000);
        if (s.compositor)
            QTRY_VERIFY(m_context->compositor.windows().size() == 2);
        if (s.media)
            QTRY_VERIFY(!m_context->media.items().isEmpty());
        if (s.welcomed)
            QTRY_COMPARE(focus(), "hero:open");
    }
    void stop()
    {
        m_engine.reset();
        m_context.reset();
        m_fake.reset();
        if (m_accounts) {
            m_accounts->kill();
            m_accounts->waitForFinished(5000);
            m_accounts.reset();
        }
        m_dir.reset();
        QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
    }
    QString fileText(const QString &name)
    {
        QFile f(m_dir->path() + "/" + name);
        return f.open(QIODevice::ReadOnly) ? QString::fromUtf8(f.readAll()) : QString();
    }
    QJsonObject deviceFile()
    {
        return QJsonDocument::fromJson(fileText("accounts/state/device.json").toUtf8()).object();
    }
    QVariantMap account(const QString &id) { return m_context->accounts.account(id); }
    QQuickItem *named(const QString &objectName)
    {
        QQuickItem *found = nullptr;
        std::function<void(QQuickItem *)> search = [&](QQuickItem *root) {
            if (root->isVisible() && root->objectName() == objectName)
                found = root;
            const auto children = root->childItems();
            for (auto *c : children)
                search(c);
        };
        search(m_window->contentItem());
        return found;
    }
    QString textOf(const QString &objectName)
    {
        QQuickItem *item = named(objectName);
        return item ? item->property("text").toString() : QString("<missing " + objectName + ">");
    }
    // type into the on-screen keyboard that is open, then confirm
    void enterText(const QString &text)
    {
        QTRY_COMPARE(screen(), "keyboard");
        js("topScreen().value = ''");
        type(text);
        key(Qt::Key_Return);
    }
    // choose an entry of an open list menu by its position
    void chooseMenu(int index)
    {
        QTRY_COMPARE(screen(), "menu");
        QVERIFY(js(QStringLiteral("topScreen().focusNav('menu:%1')").arg(index)).toBool());
        key(Qt::Key_Return);
    }
    void activate(const QString &navId)
    {
        QTRY_VERIFY2(navIds().contains(navId), qPrintable(navId + " not in " + navIds().join(' ')));
        QVERIFY(js(QStringLiteral("topScreen().focusNav('%1')").arg(navId)).toBool());
        key(Qt::Key_Return);
    }
    void pin(const QString &digits)
    {
        QTRY_COMPARE(screen(), "pin");
        QTRY_VERIFY(!js("topScreen().busy || topScreen().locked").toBool());
        type(digits);
    }
    int page() { return js("home.page").toInt(); }
    qreal rowX(const char *row) { return js(QStringLiteral("home.rows.filter(function (r) { return r.objectName === '%1' })[0].flick.contentX").arg(row)).toDouble(); }
    void drag(QPoint from, QPoint to)
    {
        QTest::mouseMove(m_window, from);
        QTest::mousePress(m_window, Qt::LeftButton, Qt::NoModifier, from);
        for (int i = 1; i <= 10; ++i) {
            QTest::mouseMove(m_window, from + (to - from) * i / 10);
            QTest::qWait(30);
        }
        QTest::qWait(200); // let it come to rest: no fling
        QTest::mouseRelease(m_window, Qt::LeftButton, Qt::NoModifier, to);
        QCoreApplication::processEvents();
    }
    void wheel(QPoint at, QPoint delta)
    {
        QWheelEvent event(at, m_window->mapToGlobal(at), QPoint(), delta, Qt::NoButton, Qt::NoModifier,
                          Qt::NoScrollPhase, false);
        QCoreApplication::sendEvent(m_window, &event);
        QCoreApplication::processEvents();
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
        const qreal halo = item->property("ring").toBool() ? 6 * u * scale : 0;
        const qreal mx = box.width() * (scale - 1) / 2 + halo - 1.0;
        const qreal my = box.height() * (scale - 1) / 2 + halo - 1.0;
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
        return {};
    }

    void openScene(const QString &scene)
    {
        if (scene == "home") {
            js("goHome()");
        } else if (scene == "mediadetails") {
            js("open('mediadetails', { item: media[0] })");
        } else if (scene == "pin") {
            js("open('pin', { heading: 'PIN' })");
        } else if (scene == "pin4") {
            js("open('pin', { account: Accounts.list[0], heading: 'PIN', digits: 4, hint: 'x' })");
        } else if (scene.startsWith("setup:")) {
            js(QStringLiteral("open('setup', { greeter: %1 }).show('%2')")
                   .arg(m_context->platform.greeter() ? "true" : "false", scene.mid(6)));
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

    void homeNavigationWithArrows()
    {
        start();
        QCOMPARE(page(), 0);
        key(Qt::Key_Down);
        QCOMPARE(focus(), "home:netflix");
        QCOMPARE(page(), 1);
        key(Qt::Key_Right);
        QCOMPARE(focus(), "home:youtube");
        key(Qt::Key_Down); // nothing below the last row
        QCOMPARE(focus(), "home:youtube");
        key(Qt::Key_Up);
        QCOMPARE(focus(), "hero:open");
        QCOMPARE(page(), 0);
        key(Qt::Key_Down);
        QCOMPARE(focus(), "home:youtube"); // the row remembers
        key(Qt::Key_Up);
        key(Qt::Key_Right);
        QCOMPARE(focus(), "hero:more");
        key(Qt::Key_Up);
        QCOMPARE(focus(), "nav:home");
        key(Qt::Key_Right);
        QCOMPARE(focus(), "nav:settings");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "settings");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(focus(), "nav:settings");
        key(Qt::Key_Right);
        QCOMPARE(focus(), "nav:account");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "account");
        key(Qt::Key_Escape);
        QTRY_COMPARE(focus(), "nav:account");
        key(Qt::Key_Escape); // never leaves home, goes to the default item
        QCOMPARE(screen(), "home");
        QCOMPARE(focus(), "hero:open");
    }
    void theMenuButtonSlidesTheSideMenuOut()
    {
        start();
        key(Qt::Key_Up);
        QCOMPARE(focus(), "nav:home");
        key(Qt::Key_Left); // focusing the logo opens it
        QTRY_COMPARE(screen(), "side");
        QCOMPARE(focus(), "side:home");
        QCOMPARE(navIds(), (QStringList{"side:home", "side:apps", "side:games", "side:store", "side:running", "side:settings"}));
        key(Qt::Key_Right);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(focus(), "nav:home"); // not the logo, or it would open again
        key(Qt::Key_Left);
        key(Qt::Key_Down, 2);
        QCOMPARE(focus(), "side:games");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "apps");
        QVERIFY(navIds().contains("grid:moonlight"));
        QVERIFY(!navIds().contains("grid:netflix"));
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
        // with the mouse: a click opens it, a click beside it closes it
        click("nav:menu");
        QTRY_COMPARE(screen(), "side");
        QTest::qWait(300);
        QTest::mouseClick(m_window, Qt::LeftButton, Qt::NoModifier, QPoint(900, 400));
        QTRY_COMPARE(screen(), "home");
        click("nav:menu");
        click("side:running");
        QTRY_COMPARE(screen(), "switcher");
    }
    void withoutContinueWatchingTheHeroShowsTheLastApp()
    {
        start();
        QCOMPARE(textOf("heroTitle"), "Netflix");
        QCOMPARE(js("home.rows.length").toInt(), 1);
        QVERIFY(!named("continueRow"));
        QTRY_VERIFY(textOf("heroText").contains("Jellyfin")); // how to fill the row
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        QCOMPARE(screen(), "settings");
        QCOMPARE(js("topScreen().page").toString(), "media");
    }
    void continueWatchingComesAboveApps()
    {
        start({.media = true});
        QCOMPARE(textOf("heroTitle"), QStringLiteral("Severní záře"));
        QCOMPARE(page(), 0);
        QQuickItem *rows = named("rowsArea");
        QVERIFY(rows);
        // only the top of the first row peeks from the bottom edge
        QTRY_VERIFY(m_window->height() - rows->y() < 60);
        QVERIFY(named("continueRow")->mapToScene({}).y() < named("appsRow")->mapToScene({}).y());
        key(Qt::Key_Down);
        QCOMPARE(focus(), "show:jellyfin-1.t0");
        QCOMPARE(page(), 1);
        QTRY_VERIFY(rows->y() < m_window->height() * 0.65);
        key(Qt::Key_Right);
        QCOMPARE(textOf("heroTitle"), QStringLiteral("Poslední přívoz"));
        key(Qt::Key_Down);
        QCOMPARE(focus(), "home:netflix");
        QCOMPARE(page(), 2);
        key(Qt::Key_Up);
        QCOMPARE(focus(), "show:jellyfin-1.t1");
        key(Qt::Key_Up);
        QCOMPARE(focus(), "hero:open");
        QCOMPARE(page(), 0);
        key(Qt::Key_Return); // resumes what the hero shows
        QTRY_VERIFY(fileText("media/calls.log").contains("[\"play\", \"jellyfin-1.t1\", \"--json\"]"));
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        QCOMPARE(screen(), "mediadetails");
        QCOMPARE(focus(), "media:resume");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "home");
    }
    void continueWatchingAppearsAndDisappearsLive()
    {
        start();
        QVERIFY(!named("continueRow"));
        QDir().mkpath(m_dir->path() + "/media");
        QFile f(m_dir->path() + "/media/servers.json");
        QVERIFY(f.open(QIODevice::WriteOnly));
        const QJsonObject server{{"id", "emby-1"}, {"type", "emby"}, {"name", "Emby"}, {"url", "http://x.y"},
                                 {"user", "a"}, {"signedIn", true}};
        f.write(QJsonDocument(QJsonArray{server}).toJson());
        f.close();
        m_context->media.poll();
        QTRY_VERIFY(named("continueRow"));
        QTRY_VERIFY(!focus().isEmpty());
        key(Qt::Key_Down);
        QCOMPARE(focus(), "show:emby-1.t0");
        QVERIFY(QFile::remove(f.fileName()));
        m_context->media.poll();
        QTRY_VERIFY(!named("continueRow"));
        QTRY_VERIFY(!focus().isEmpty());
        QTRY_VERIFY(page() <= 1);
    }
    void rowsCanBeDraggedWithoutActivating()
    {
        start({.media = true});
        key(Qt::Key_Down);
        QTest::qWait(500);
        const QPoint card = pointOf("show:jellyfin-1.t2");
        QVERIFY(!named("edgeFade") || !named("edgeFade")->isVisible());
        drag(card, card - QPoint(400, 0));
        QTRY_VERIFY(rowX("continueRow") > 250);
        QCOMPARE(page(), 1);
        QVERIFY(!fileText("media/calls.log").contains("\"play\""));
        QTRY_VERIFY(named("edgeFade")); // the left edge fades once the row is scrolled
        const qreal scrolled = rowX("continueRow");
        drag(card - QPoint(200, 0), card);
        QTRY_VERIFY(rowX("continueRow") < scrolled);
        // and applications are not started by dragging them
        const QPoint tile = pointOf("home:youtube");
        drag(tile, tile - QPoint(300, 0));
        QTRY_VERIFY(rowX("appsRow") > 150);
        QTest::qWait(150);
        QVERIFY(launchLog().isEmpty());
    }
    void verticalDragAndWheelMoveBetweenPages()
    {
        start({.media = true});
        drag({700, 500}, {700, 300});
        QTRY_COMPARE(page(), 1);
        drag({700, 200}, {700, 420});
        QTRY_COMPARE(page(), 0);
        QVERIFY(launchLog().isEmpty());
        wheel({600, 300}, {0, -120});
        QCOMPARE(page(), 1);
        QTest::qWait(400);
        wheel({600, 300}, {0, -120});
        QCOMPARE(page(), 2);
        QTest::qWait(400);
        wheel({600, 300}, {0, 120});
        QCOMPARE(page(), 1);
        // sideways over a row scrolls that row only
        QTest::qWait(500);
        const QPoint card = pointOf("show:jellyfin-1.t1");
        wheel(card, {-360, 0});
        QTRY_VERIFY(rowX("continueRow") > 100);
        QCOMPARE(page(), 1);
        QCOMPARE(rowX("appsRow"), 0.0);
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
        QTRY_COMPARE(textOf("heroTitle"), "YouTube");
        QTRY_COMPARE(focus(), "home:youtube");
    }
    void logosSitOnWhiteTiles()
    {
        start();
        QCOMPARE(m_context->apps.app("netflix")["tile"].toString(), "light");
        QTRY_VERIFY(js("home.rows[0].focusables()[0].lightTile").toBool());
        // an application without a logo keeps its name on its own colour
        js("open('apps')");
        QTRY_VERIFY(!js("topScreen().find('grid:moonlight').lightTile").toBool());
    }

    void everythingReachableAndUnclipped_data()
    {
        QTest::addColumn<QString>("who");
        QTest::addColumn<QSize>("size");
        QTest::addColumn<QString>("tiles");
        QTest::newRow("640x360") << "jirka" << QSize(640, 360) << "medium";
        QTest::newRow("640x360 large") << "jirka" << QSize(640, 360) << "large";
        QTest::newRow("1500x800 large") << "jirka" << QSize(1500, 800) << "large";
        QTest::newRow("3840x2160") << "jirka" << QSize(3840, 2160) << "small";
        QTest::newRow("narrow 1000x900") << "jirka" << QSize(1000, 900) << "medium";
        QTest::newRow("wide 1900x700") << "jirka" << QSize(1900, 700) << "medium";
        QTest::newRow("greeter 640x360") << "greeter" << QSize(640, 360) << "medium";
        QTest::newRow("greeter 1500x800") << "greeter" << QSize(1500, 800) << "medium";
        QTest::newRow("greeter 3840x2160") << "greeter" << QSize(3840, 2160) << "medium";
        QTest::newRow("greeter 1000x900") << "greeter" << QSize(1000, 900) << "medium";
    }
    void everythingReachableAndUnclipped()
    {
        QFETCH(QString, who);
        QFETCH(QSize, size);
        QFETCH(QString, tiles);
        const bool greeter = who == "greeter";
        start({.size = size, .media = !greeter, .accounts = who, .greeter = greeter, .live = !greeter});
        QStringList scenes;
        if (greeter) {
            m_context->accounts.refreshSessions();
            QTRY_VERIFY(!m_context->accounts.sessions().isEmpty());
            QTRY_VERIFY(navIds().contains("person:jirka"));
            scenes = {"home", "sessions", "accountform", "adminpick", "pin", "pin4", "confirm", "keyboard",
                      "setup:language", "setup:picture", "setup:network", "setup:account"};
        } else {
            m_context->config.set("ui.tileSize", tiles);
            scenes = {"home", "edit", "menu", "apps", "store", "details", "addapp", "keyboard", "confirm",
                      "switcher", "quick", "picker", "side", "account", "mediadetails", "mediaadd", "plexlink",
                      "pin", "accountform", "setup:apps", "setup:browser", "setup:controls", "setup:media",
                      "setup:done"};
            for (const char *page : {"picture", "accounts", "wifi", "bluetooth", "audio", "browser", "media",
                                     "remote", "appearance", "hardware", "install", "updates", "system"})
                scenes << QStringLiteral("settings:%1").arg(page);
        }
        QStringList problems;
        for (const QString &scene : std::as_const(scenes)) {
            js("closeAll()");
            if (!greeter)
                js("goHome()");
            QTest::qWait(30);
            openScene(scene);
            if (scene == "settings:accounts")
                QTRY_VERIFY(navIds().contains("acc:user:anna"));
            if (scene == "settings:media")
                QTRY_VERIFY(navIds().contains("media:server:jellyfin-1"));
            if (scene == "plexlink") {
                QTRY_VERIFY(named("plexCode"));
                QTest::qWait(60);
            }
            const QStringList expected = navIds();
            QVERIFY2(!expected.isEmpty(), qPrintable(scene));
            QTRY_VERIFY2(!focus().isEmpty(), qPrintable(scene + ": nothing focused"));
            QSet<QString> unique(expected.begin(), expected.end());
            QVERIFY2(unique.size() == expected.size(), qPrintable(scene + ": duplicate navIds " + expected.join(',')));
            const QString page = scene.startsWith("settings:") ? scene.mid(9) : QString();
            const int depth = js("stack.length").toInt();
            QStringList queue{focus()};
            QSet<QString> seen{focus()};
            while (!queue.isEmpty()) {
                const QString from = queue.takeFirst();
                for (const auto k : {Qt::Key_Up, Qt::Key_Down, Qt::Key_Left, Qt::Key_Right}) {
                    // the menu button opens the side menu by being selected
                    while (js("stack.length").toInt() > depth)
                        js("close(topScreen())");
                    if (js("stack.length").toInt() < depth) { // an arrow that closes the screen
                        openScene(scene);
                        QTRY_VERIFY(!focus().isEmpty());
                    }
                    if (!page.isEmpty())
                        js(QStringLiteral("topScreen().page = '%1'").arg(page));
                    js(QStringLiteral("(function () { var t = topScreen(); t.trail = null; t.focusNav('%1') })()").arg(from));
                    if (focus() != from)
                        continue;
                    if (k == Qt::Key_Up) { // check this item once
                        QString problem = "?";
                        for (int i = 0; i < 30 && !problem.isEmpty(); ++i) {
                            problem = visibilityProblem();
                            if (!problem.isEmpty())
                                QTest::qWait(25);
                        }
                        if (!problem.isEmpty())
                            problems << scene + " " + problem;
                    }
                    key(k);
                    if (screen() == "side" && scene != "side")
                        seen << "nav:menu"; // selecting the menu button opens the menu at once
                    QTRY_VERIFY2(!focus().isEmpty(), qPrintable(scene + ": focus lost after " + from));
                    const QString to = focus();
                    if (expected.contains(to) && !seen.contains(to)) {
                        seen << to;
                        queue << to;
                    }
                }
            }
            while (js("stack.length").toInt() > depth)
                js("close(topScreen())");
            QStringList missing;
            for (const auto &id : expected)
                if (!seen.contains(id))
                    missing << id;
            if (!missing.isEmpty())
                problems << scene + " unreachable: " + missing.join(", ");
            if (!page.isEmpty())
                js(QStringLiteral("topScreen().page = '%1'").arg(page));
            // the credit belongs to the system page and nowhere else
            const int count = credits(m_window->contentItem()).size();
            if (count != (scene == "settings:system" ? 1 : 0))
                problems << QStringLiteral("%1: %2 credits visible").arg(scene).arg(count);
        }
        QVERIFY2(problems.isEmpty(), qPrintable('\n' + problems.join('\n')));
    }

    void creditOnlyUnderSystem()
    {
        start();
        QCOMPARE(credits(m_window->contentItem()).size(), 0);
        openScene("settings:system");
        const auto found = credits(m_window->contentItem());
        QCOMPARE(found.size(), 1);
        QCOMPARE(found.first()->property("text").toString(), "Built with <3 by Nieuport Labs");
        const QRectF r = found.first()->mapRectToScene(found.first()->boundingRect());
        QVERIFY(r.width() > 150 && r.height() >= 20);
        QVERIFY(QRectF(0, 0, 1280, 720).contains(r));
        // the official wallpapers no longer carry it either
        for (const char *name : {"midnight", "lagoon", "graphite"}) {
            QFile f(QStringLiteral(SOURCE_DIR "/../branding/out/wallpaper-%1.svg").arg(name));
            QVERIFY(f.open(QIODevice::ReadOnly));
            QVERIFY(!f.readAll().contains("fill=\"#f3f5fa\" opacity=\"0.42\""));
        }
        QFile splash(SOURCE_DIR "/../branding/out/boot-splash.svg");
        QVERIFY(splash.open(QIODevice::ReadOnly));
        QVERIFY(!splash.readAll().contains("opacity=\"0.5\""));
    }

    void resizingKeepsFocusVisible()
    {
        start({.media = true});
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
        key(Qt::Key_Up);
        QVERIFY(walkTo("nav:settings", {Qt::Key_Right, Qt::Key_Right}));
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
        key(Qt::Key_Menu);
        QCOMPARE(screen(), "switcher");
        // pressing it again leaves the overview for the screen below
        key(Qt::Key_Menu);
        QCOMPARE(screen(), "home");
        key(Qt::Key_Menu);
        QCOMPARE(screen(), "switcher");
        QCOMPARE(js("stack.length").toInt(), 1);
        // the quick settings are one step from the overview
        activate("overview:quick");
        QCOMPARE(screen(), "quick");
        QCOMPARE(focus(), "quick:home");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "switcher");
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
        // a second trigger goes back to the application it came from
        m_fake->requests.clear();
        hotCornerFrom(0);
        QTRY_COMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("activate").value("id").toInt(), 2);
        hotCornerFrom(2);
        QTRY_COMPARE(screen(), "switcher");
        // Escape goes back to the application too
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
        click("overview:back");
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
        js("open('quick')");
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

    void installationShowsHowFarItIs()
    {
        qputenv("FAKE_INSTALL_STEP", "1");
        start();
        js("open('store')");
        js("open('details', { appId: 'steam' })");
        QCOMPARE(focus(), "detail:install");
        key(Qt::Key_Return);
        QTRY_COMPARE(m_context->apps.progress().value("steam").toInt(), 55);
        QTRY_VERIFY(m_context->apps.app("steam")["installed"].toBool());
        QTRY_VERIFY(m_context->apps.progress().isEmpty());
        qunsetenv("FAKE_INSTALL_STEP");
    }

    void startingAnApplicationIsShownUntilItFails()
    {
        start();
        // netflix already has a window: nothing to wait for
        js("launch(Catalog.app('netflix'))");
        QCOMPARE(js("startingId").toString(), "");
        js("launch(Catalog.app('youtube'))");
        QCOMPARE(js("startingId").toString(), "youtube");
        m_context->apps.actionFinished("launch", "youtube", false, "nope");
        QCOMPARE(js("startingId").toString(), "");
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

    void braveIsDownloadedAndRemovedFromTheSettings()
    {
        start();
        js("open('settings', { page: 'browser' })");
        QTRY_VERIFY(navIds().contains("engine:install"));
        QVERIFY(!navIds().contains("engine:remove"));
        js("topScreen().focusNav('engine:install')");
        key(Qt::Key_Return);
        QTRY_VERIFY(navIds().contains("engine:remove"));
        js("topScreen().focusNav('engine:remove')");
        key(Qt::Key_Return);
        QTRY_VERIFY(!navIds().contains("engine:remove"));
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
        QCOMPARE(focus(), "overview:home");
    }

    void firstStartRunsTheSetupOnce()
    {
        start({.welcomed = false});
        QTRY_COMPARE(screen(), "setup");
        // without an account service the session setup also asks for language and picture
        QTRY_COMPARE(focus(), "setup:lang:cs");
        key(Qt::Key_Escape); // leaving it asks first
        QCOMPARE(screen(), "confirm");
        key(Qt::Key_Escape);
        QCOMPARE(screen(), "setup");
        const QStringList steps{"language", "picture", "apps", "browser", "controls", "media", "done"};
        for (int i = 0; i < steps.size(); ++i) {
            QTRY_COMPARE(js("topScreen().step").toString(), steps.at(i));
            activate("setup:next");
        }
        QCOMPARE(screen(), "home");
        QTRY_VERIFY(m_context->platform.welcomed());
        QTRY_COMPARE(focus(), "hero:open");
    }

    void mouseWorks()
    {
        start();
        key(Qt::Key_Down);
        QTest::qWait(500);
        const QPoint centre = pointOf("home:youtube");
        QTest::mouseMove(m_window, centre - QPoint(3, 3));
        QTest::mouseMove(m_window, centre);
        QTRY_COMPARE(focus(), "home:youtube");
        QTest::mouseClick(m_window, Qt::LeftButton, Qt::NoModifier, centre);
        QTRY_COMPARE(launchLog(), "youtube\n");
    }

    // a pointer left lying on the screen must not take over when things move under it
    void restingPointerDoesNotStealTheHomeSelection()
    {
        start();
        key(Qt::Key_Down);
        QTest::qWait(500);
        const QString first = focus();
        const QPoint second = pointOf("home:youtube");
        QVERIFY(first != "home:youtube");
        key(Qt::Key_Up);
        QTest::qWait(500);
        QTest::mouseMove(m_window, second - QPoint(3, 3));
        QTest::mouseMove(m_window, second);
        QTest::qWait(300);
        QVERIFY(walkTo("hero:open", {Qt::Key_Left, Qt::Key_Up, Qt::Key_Down, Qt::Key_Left}));
        key(Qt::Key_Down);
        QTest::qWait(700); // the rows slide up under the pointer
        QCOMPARE(focus(), first);
        // really moving the mouse selects again
        QTest::mouseMove(m_window, second + QPoint(4, 4));
        QTRY_COMPARE(focus(), "home:youtube");
    }

    void restingPointerDoesNotLeaveTheSettingsMenu()
    {
        start();
        js("open('settings', { page: 'wifi' })");
        QTest::qWait(400);
        const QPoint row = pointOf("wifi:refresh");
        QVERIFY(row.x() >= 0);
        js("closeAll()");
        QTest::qWait(100);
        QTest::mouseMove(m_window, row - QPoint(3, 3));
        QTest::mouseMove(m_window, row);
        js("open('settings', { page: 'picture' })");
        QTest::qWait(400);
        QVERIFY(js("topScreen().focusNav('cat:picture')").toBool());
        for (const char *category : {"cat:accounts", "cat:wifi", "cat:bluetooth", "cat:audio"}) {
            key(Qt::Key_Down);
            QTest::qWait(500);
            QCOMPARE(focus(), category);
        }
    }

    void onlyTheLiveSystemOffersToInstall()
    {
        start();
        js("open('settings')");
        QTest::qWait(300);
        QVERIFY(!navIds().contains("cat:install"));
        js("closeAll()");
        js("open('side')");
        QVERIFY(!navIds().contains("side:install"));
    }

    void installingNeedsAConfirmationAndShowsItsProgress()
    {
        start({.accounts = "jirka", .live = true});
        QTRY_VERIFY(m_context->installer.available());
        js("open('side')");
        QTRY_VERIFY(navIds().contains("side:install"));
        activate("side:install");
        QTRY_COMPARE(screen(), "settings");
        QTRY_VERIFY(navIds().contains("disk:sda"));
        // the medium itself cannot be chosen
        QVERIFY(!navIds().contains("disk:sdb"));
        activate("disk:sda");
        QTRY_COMPARE(screen(), "confirm");
        QCOMPARE(focus(), "confirm:cancel");
        key(Qt::Key_Return);
        QTRY_COMPARE(screen(), "settings");
        QVERIFY(!fileText("install/calls.log").contains("start"));
        activate("disk:sda");
        QTRY_COMPARE(screen(), "confirm");
        activate("confirm:ok");
        QTRY_COMPARE_WITH_TIMEOUT(m_context->installer.state(), "done", 15000);
        QVERIFY(fileText("install/calls.log").contains("start sda-500107862016"));
        QTRY_VERIFY(navIds().contains("install:reboot"));
        QVERIFY(!navIds().contains("disk:sda"));
    }

    void aFailedInstallationCanBeRepeated()
    {
        start({.accounts = "jirka", .live = true});
        QTRY_VERIFY(m_context->installer.available());
        js("open('settings', { page: 'install' })");
        activate("disk:sdc");
        activate("confirm:ok");
        QTRY_COMPARE_WITH_TIMEOUT(m_context->installer.state(), "failed", 15000);
        QVERIFY(m_context->installer.message().contains("read error"));
        QTRY_VERIFY(navIds().contains("disk:sda"));
    }

    void anInstalledSystemIsUpdatedFromTheSettings()
    {
        start({.accounts = "jirka", .installed = true});
        QTRY_VERIFY(m_context->updater.installed());
        js("open('settings', { page: 'updates' })");
        activate("update:check");
        QTRY_VERIFY(navIds().contains("update:install"));
        activate("update:install");
        QTRY_COMPARE(screen(), "confirm");
        QCOMPARE(focus(), "confirm:cancel");
        activate("confirm:ok");
        QTRY_COMPARE_WITH_TIMEOUT(m_context->updater.state(), "done", 15000);
        QVERIFY(fileText("update/calls.log").contains("start"));
        QTRY_VERIFY(navIds().contains("update:reboot"));
        activate("update:apps");
        QTRY_VERIFY(fileText("update/calls.log").contains("apps"));
    }

    void theLiveSystemOnlyUpdatesApplications()
    {
        start({.live = true});
        js("open('settings', { page: 'updates' })");
        QTRY_VERIFY(navIds().contains("update:apps"));
        QVERIFY(!navIds().contains("update:check"));
    }

    // ---- accounts in a session ------------------------------------------------------
    void accountMenuSwitchesAndSignsOut()
    {
        start({.accounts = "jirka"});
        QTRY_VERIFY(m_context->accounts.me()["id"] == "jirka");
        click("nav:account");
        QTRY_COMPARE(screen(), "account");
        QCOMPARE(navIds(), (QStringList{"account:switch", "account:logout", "account:keyboard", "account:suspend",
                                        "account:reboot", "account:poweroff"}));
        QCOMPARE(focus(), "account:switch");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "confirm");
        QCOMPARE(focus(), "confirm:cancel");
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        QTRY_COMPARE(fileText("fake.session.log"), "switch\n");
        click("nav:account");
        click("account:logout");
        click("confirm:ok");
        QTRY_COMPARE(fileText("fake.session.log"), "switch\nlogout\n");
    }
    void withoutAccountsOnlyPowerIsOffered()
    {
        start();
        click("nav:account");
        QTRY_COMPARE(screen(), "account");
        QCOMPARE(navIds(), (QStringList{"account:keyboard", "account:suspend", "account:reboot", "account:poweroff"}));
    }
    void ownAccountIsManagedInSettings()
    {
        start({.accounts = "jirka"});
        openScene("settings:accounts");
        activate("acc:name");
        enterText("Jiri");
        QTRY_COMPARE(account("jirka")["name"].toString(), "Jiri");
        activate("acc:color:#2c8a63");
        QTRY_COMPARE(account("jirka")["avatar"].toMap()["color"].toString(), "#2c8a63");
        activate("acc:autologin");
        QTRY_COMPARE(m_context->accounts.autologin(), "jirka");
        // changing the own PIN needs the current one, and the new one twice
        activate("acc:pin");
        chooseMenu(0);
        pin("1234");
        pin("864213");
        activate("pin:ok");
        QTest::qWait(50);
        pin("864213");
        QTRY_COMPARE(account("jirka")["pin_length"].toInt(), 6);
        QCOMPARE(screen(), "settings");
    }
    void administratorManagesOtherAccounts()
    {
        start({.accounts = "jirka"});
        openScene("settings:accounts");
        activate("acc:add");
        QCOMPARE(screen(), "accountform");
        activate("form:name");
        enterText("Eva");
        activate("form:kind:child");
        activate("form:create");
        QTRY_VERIFY(!account("eva").isEmpty());
        QVERIFY(account("eva")["child"].toBool());
        QTRY_COMPARE(screen(), "settings");
        activate("acc:user:eva");
        QTRY_COMPARE(screen(), "menu");
        activate("menu:2"); // set a PIN
        pin("5555");
        activate("pin:ok");
        QTest::qWait(50);
        pin("5555");
        QTRY_VERIFY(account("eva")["has_pin"].toBool());
        // delete, keeping the files, after a question
        activate("acc:user:eva");
        QTRY_COMPARE(screen(), "menu");
        const int last = js("topScreen().options.length - 1").toInt();
        activate(QStringLiteral("menu:%1").arg(last));
        chooseMenu(0);
        QTRY_COMPARE(screen(), "confirm");
        activate("confirm:ok");
        QTRY_VERIFY(account("eva").isEmpty());
    }
    void childAccountsCannotChangeSharedSettings()
    {
        start({.accounts = "deti"});
        QTRY_VERIFY(m_context->accounts.me()["child"].toBool());
        openScene("settings:picture");
        for (const QString &id : navIds())
            QVERIFY2(!id.startsWith("overscan") && !id.startsWith("surround") && !id.startsWith("picture:"), qPrintable(id));
        js("goHome()");
        openScene("settings:wifi");
        QVERIFY(!navIds().contains("wifi:power"));
        for (const QString &id : navIds())
            QVERIFY2(!id.startsWith("net:"), qPrintable(id));
        js("goHome()");
        openScene("settings:accounts");
        QVERIFY(navIds().contains("acc:name"));
        for (const char *id : {"acc:add", "acc:autologin", "acc:user:jirka"})
            QVERIFY2(!navIds().contains(id), id);
    }
    void pictureIsStoredForTheWholeDevice()
    {
        start({.accounts = "anna"});
        QTRY_VERIFY(m_context->accounts.me()["id"] == "anna");
        openScene("settings:picture");
        activate("overscan:top:++");
        activate("overscan:top:++");
        QTRY_COMPARE(m_fake->overscan["top"].toInt(), 20);
        QTRY_COMPARE_WITH_TIMEOUT(deviceFile()["overscan"].toObject()["top"].toInt(), 20, 8000);
        QCOMPARE(m_context->config.value("overscan.top").toInt(), 0); // not in the user's file
        QCOMPARE(m_context->display.overscan()["top"].toInt(), 20);
        activate("surround:color");
        QTRY_COMPARE_WITH_TIMEOUT(deviceFile()["surround"].toObject()["mode"].toString(), "color", 8000);
        QTRY_COMPARE(lastRequest("set_surround")["mode"].toString(), "color");
        // the blurred surround is uploaded so that every account can read it
        activate("surround:blur");
        QTRY_VERIFY_WITH_TIMEOUT(!deviceFile()["surround"].toObject()["image"].toString().isEmpty(), 15000);
        QTRY_COMPARE(lastRequest("set_surround")["image"].toString(),
                     deviceFile()["surround"].toObject()["image"].toString());
    }

    // somebody else changes the picture (another process, the service as root)
    void deviceChangesFromOutsideReachTheCompositor()
    {
        start({.accounts = "greeter", .greeter = true});
        QVERIFY(deviceFile().isEmpty()); // not even there yet
        for (const int top : {25, 0, 40}) {
            bool stored = false;
            Accounts other(m_context->accounts.programs());
            other.send({{"op", "set_device"}, {"overscan", QVariantMap{{"top", top}}}}, this,
                       [&](const QVariantMap &r) { stored = r["ok"].toBool(); });
            QTRY_VERIFY_WITH_TIMEOUT(stored, 10000);
            QTRY_COMPARE(m_context->display.overscan()["top"].toInt(), top);
            QTRY_COMPARE(m_fake->overscan["top"].toInt(), top);
        }
    }

    // ---- media servers --------------------------------------------------------------
    void mediaServerIsAddedWithTheSecretOnStandardInput()
    {
        start();
        openScene("settings:media");
        activate("media:add");
        QCOMPARE(screen(), "mediaadd");
        activate("mediaadd:url");
        enterText("192.168.1.10:8096");
        activate("mediaadd:user");
        enterText("jirka");
        activate("mediaadd:password");
        enterText("wrong");
        activate("mediaadd:connect");
        QTRY_VERIFY(js("topScreen().problem.indexOf('401') >= 0").toBool());
        QCOMPARE(screen(), "mediaadd");
        activate("mediaadd:password");
        enterText("hunter22");
        activate("mediaadd:connect");
        QTRY_COMPARE(screen(), "settings");
        const QString log = fileText("media/calls.log");
        QVERIFY(log.contains("[\"add\", \"--type\", \"jellyfin\", \"--url=http://192.168.1.10:8096\"]"));
        QVERIFY(log.contains("stdin hunter22"));
        for (const QString &line : log.split('\n'))
            if (line.startsWith("argv"))
                QVERIFY2(!line.contains("hunter22"), qPrintable(line));
        QCOMPARE(log.count("\"add\""), 1); // the second attempt reused the server
        QTRY_VERIFY(navIds().contains("media:server:jellyfin-1"));
        QTRY_VERIFY(!m_context->media.items().isEmpty());
        activate("media:server:jellyfin-1");
        chooseMenu(2); // remove
        activate("confirm:ok");
        QTRY_VERIFY(m_context->media.servers().isEmpty());
    }
    void cancellingAFailedSignInForgetsTheServer()
    {
        start();
        openScene("settings:media");
        activate("media:add");
        activate("mediaadd:url");
        enterText("unreachable.example:1");
        activate("mediaadd:user");
        enterText("a");
        activate("mediaadd:connect");
        QTRY_VERIFY(js("topScreen().problem !== ''").toBool());
        activate("mediaadd:url");
        enterText("media.example.org:8096");
        activate("mediaadd:password");
        enterText("wrong");
        activate("mediaadd:connect");
        QTRY_VERIFY(js("topScreen().added && !topScreen().busy").toBool());
        key(Qt::Key_Escape);
        QTRY_VERIFY(fileText("media/calls.log").contains("[\"remove\", \"jellyfin-1\"]"));
    }
    void plexIsLinkedWithACode()
    {
        start();
        openScene("settings:media");
        activate("media:add");
        activate("mediaadd:type:plex");
        activate("mediaadd:plex");
        QCOMPARE(screen(), "plexlink");
        QTRY_COMPARE(textOf("plexCode"), "WXYZ");
        QDir().mkpath(m_dir->path() + "/media");
        QFile ok(m_dir->path() + "/media/plex-ok");
        QVERIFY(ok.open(QIODevice::WriteOnly));
        ok.close();
        QTRY_COMPARE_WITH_TIMEOUT(screen(), "settings", 8000);
        QTRY_VERIFY(navIds().contains("media:server:plex-1"));
    }

    // ---- login screen ---------------------------------------------------------------
    void theFirstAccountMadeElsewhereGetsTheFocus()
    {
        start({.accounts = "greeter", .seed = "empty", .greeter = true});
        QTRY_COMPARE(screen(), "setup");
        // somebody else (a root shell, another screen) creates the first administrator
        QProcess create;
        create.start("python3", {SOURCE_DIR "/../accounts/bin/polaris-accounts", "request"});
        create.write("{\"op\": \"create_first_admin\", \"name\": \"Test\", \"pin\": \"1234\"}");
        create.closeWriteChannel();
        QVERIFY(create.waitForFinished(20000));
        m_context->accounts.refresh();
        QTRY_COMPARE(screen(), "home");
        QTRY_COMPARE(focus(), "person:test");
    }
    void signingInWithAPin()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_COMPARE(focus(), "person:anna");
        QTest::qWait(200); // the cards are positioned with the next frame; arrows go by position
        QVERIFY2(walkTo("person:jirka", {Qt::Key_Right, Qt::Key_Right, Qt::Key_Right}), qPrintable(focus() + " of " + navIds().join(" ")));
        key(Qt::Key_Return);
        QCOMPARE(screen(), "pin");
        QCOMPARE(focus(), "pin:1");
        pin("1111");
        QTRY_VERIFY(textOf("pinMessage").contains(QStringLiteral("Špatný PIN")));
        QVERIFY(!js("finished").toBool());
        QCOMPARE(js("topScreen().value").toString(), "");
        // with the arrows: 1, 2, 3, 4
        key(Qt::Key_Return);
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        key(Qt::Key_Right);
        key(Qt::Key_Return);
        key(Qt::Key_Down);
        key(Qt::Key_Left, 2);
        key(Qt::Key_Return);
        QTRY_VERIFY_WITH_TIMEOUT(js("finished").toBool(), 15000);
        QVERIFY(fileText("accounts/greetd.log").startsWith("start jirka polaris-session-run polaris"));
    }
    void signingInOnACzechNumberRow()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_VERIFY(navIds().contains("person:jirka"));
        activate("person:jirka");
        QTRY_COMPARE(screen(), "pin");
        type(QStringLiteral("+ěšč"));
        QTRY_VERIFY_WITH_TIMEOUT(js("finished").toBool(), 15000);
    }
    void signingInWithTheMouse()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_VERIFY(navIds().contains("person:jirka"));
        click("person:jirka");
        QTRY_COMPARE(screen(), "pin");
        for (const char *id : {"pin:1", "pin:2", "pin:2", "pin:erase", "pin:3", "pin:4"})
            click(id);
        QTRY_VERIFY_WITH_TIMEOUT(js("finished").toBool(), 15000);
    }
    void accountsWithoutAPinSignInDirectlyInTheChosenEnvironment()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_VERIFY(!m_context->accounts.sessions().isEmpty());
        QTRY_VERIFY(navIds().contains("person:host"));
        click("login:session");
        QTRY_COMPARE(screen(), "sessions");
        QVERIFY(navIds().contains("session:plasma"));
        QVERIFY(!navIds().contains("session:openbox")); // X11 cannot be started
        activate("session:plasma");
        QCOMPARE(screen(), "home");
        activate("person:host");
        QTRY_VERIFY_WITH_TIMEOUT(js("finished").toBool(), 15000);
        QVERIFY(fileText("accounts/greetd.log").startsWith("start host polaris-session-run plasma"));
    }
    void tooManyWrongPinsPause()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_VERIFY(navIds().contains("person:jirka"));
        activate("person:jirka");
        for (int i = 0; i < 6 && !js("topScreen().locked").toBool(); ++i) {
            pin("0000");
            QTRY_VERIFY_WITH_TIMEOUT(js("!topScreen().busy").toBool(), 15000);
            QTest::qWait(30);
        }
        QTRY_VERIFY(js("topScreen().locked").toBool());
        QVERIFY(textOf("pinMessage").contains("30 s") || textOf("pinMessage").contains(" s"));
        QTRY_COMPARE(focus(), "pin:back");
        QCOMPARE(navIds(), (QStringList{"pin:back"}));
        type("1234");
        QCOMPARE(js("topScreen().value").toString(), "");
        key(Qt::Key_Return);
        QCOMPARE(screen(), "home");
        // the account stays locked when chosen again
        m_context->accounts.refresh();
        QTRY_VERIFY(account("jirka")["locked_for"].toInt() > 0);
        activate("person:jirka");
        QTRY_VERIFY(js("topScreen().locked").toBool());
        QVERIFY(!js("finished").toBool());
    }
    void addingAnAccountNeedsAnAdministrator()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_VERIFY(navIds().contains("login:add"));
        activate("login:add");
        QCOMPARE(screen(), "accountform");
        activate("form:name");
        enterText("Eva");
        activate("form:create");
        QTRY_COMPARE(screen(), "adminpick");
        QCOMPARE(navIds(), (QStringList{"admin:jirka", "admin:cancel"}));
        key(Qt::Key_Return);
        pin("9999");
        QTRY_VERIFY(textOf("pinMessage").contains(QStringLiteral("Špatný PIN")));
        QVERIFY(account("eva").isEmpty());
        pin("1234");
        QTRY_VERIFY(!account("eva").isEmpty());
        QTRY_COMPARE(screen(), "home");
        QTRY_VERIFY(navIds().contains("person:eva"));
        // cancelling leaves nothing behind
        activate("login:add");
        activate("form:name");
        enterText("Petr");
        activate("form:create");
        QTRY_COMPARE(screen(), "adminpick");
        activate("admin:cancel");
        QCOMPARE(screen(), "accountform");
        key(Qt::Key_Escape);
        QVERIFY(account("petr").isEmpty());
    }
    void theLoginScreenOffersNothingElse()
    {
        start({.accounts = "greeter", .greeter = true});
        QTRY_VERIFY(navIds().contains("person:jirka"));
        QCOMPARE(navIds(), (QStringList{"person:anna", "person:deti", "person:host", "person:jirka", "login:add",
                                        "login:session", "login:suspend", "login:power"}));
        for (const auto k : {Qt::Key_Escape, Qt::Key_Menu, Qt::Key_HomePage})
            key(k);
        m_fake->event({{"event", "menu"}});
        m_fake->event({{"event", "overview"}, {"from", QJsonValue()}});
        QTest::qWait(100);
        QCOMPARE(screen(), "home");
        QTRY_COMPARE(lastRequest("set_hot_corner")["corner"].toString(), "off");
        click("login:suspend");
        QTRY_COMPARE(screen(), "confirm");
        activate("confirm:ok");
        QTRY_VERIFY(fileText("fake/systemctl.log").contains("suspend"));
        click("login:power");
        QTRY_COMPARE(screen(), "menu");
        QCOMPARE(navIds(), (QStringList{"menu:0", "menu:1"}));
    }
    void firstRunWizardCreatesTheAdministratorAndSignsIn()
    {
        start({.accounts = "greeter", .seed = "empty", .greeter = true});
        QTRY_COMPARE(screen(), "setup");
        QTRY_COMPARE(js("topScreen().step").toString(), "language");
        activate("setup:lang:en");
        QTRY_COMPARE(js("qsTr('Settings')").toString(), "Settings");
        QTRY_COMPARE_WITH_TIMEOUT(deviceFile()["language"].toString(), "en", 8000);
        key(Qt::Key_Escape); // the first step cannot be left
        QCOMPARE(screen(), "setup");
        activate("setup:next");
        QTRY_COMPARE(js("topScreen().step").toString(), "picture");
        activate("overscan:left:++");
        QTRY_COMPARE_WITH_TIMEOUT(deviceFile()["overscan"].toObject()["left"].toInt(), 10, 8000);
        activate("setup:next");
        QTRY_COMPARE(js("topScreen().step").toString(), "network");
        activate("setup:next");
        QTRY_COMPARE(js("topScreen().step").toString(), "account");
        activate("setup:next"); // no name yet
        QCOMPARE(js("topScreen().step").toString(), "account");
        QVERIFY(!js("topScreen().problem").toString().isEmpty());
        activate("setup:name");
        enterText("Eva");
        activate("setup:pin");
        pin("246810");
        activate("pin:ok");
        QTest::qWait(50);
        pin("246810");
        QTRY_COMPARE(screen(), "setup");
        activate("setup:autologin");
        activate("setup:next");
        QTRY_VERIFY_WITH_TIMEOUT(js("finished").toBool(), 20000);
        QVERIFY(fileText("accounts/greetd.log").startsWith("start eva "));
        QTRY_VERIFY(account("eva")["admin"].toBool());
        QCOMPARE(account("eva")["pin_length"].toInt(), 6);
        QTRY_COMPARE(m_context->accounts.autologin(), "eva");
    }
    void wizardLeavesWhenAnAccountAppears()
    {
        start({.accounts = "greeter", .seed = "empty", .greeter = true});
        QTRY_COMPARE(screen(), "setup");
        bool made = false;
        m_context->accounts.send({{"op", "create_first_admin"}, {"name", "Root made"}}, this,
                                 [&](const QVariantMap &r) { made = r["ok"].toBool(); });
        QTRY_VERIFY_WITH_TIMEOUT(made, 10000);
        m_context->accounts.refresh();
        QTRY_COMPARE_WITH_TIMEOUT(screen(), "home", 10000);
        QTRY_VERIFY(navIds().contains("person:rootmade"));
    }
    void loginScreenSaysWhenAccountsAreMissing()
    {
        start({.greeter = true});
        QTRY_VERIFY(m_context->accounts.loaded());
        QTRY_VERIFY(navIds().contains("login:retry"));
        QVERIFY(navIds().contains("login:power"));
        QTRY_COMPARE(focus(), "login:retry");
    }
};

QTEST_MAIN(TstUi)
#include "tst_ui.moc"
