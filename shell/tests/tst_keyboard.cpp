// The on-screen keyboard for applications: what is handed to wtype, the real QML
// operated by mouse and touch, closing, and the single instance.
#include <QtTest>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickView>
#include <QtQml/qqmlextensionplugin.h>

#include "art.h"
#include "compositor.h"
#include "config.h"
#include "fakecompositor.h"
#include "session.h"
#include "typer.h"

Q_IMPORT_QML_PLUGIN(PolarisKeyboardPlugin)

class TstKeyboard : public QObject {
    Q_OBJECT
    QTemporaryDir dir;
    QString m_wtype, m_log;
    std::unique_ptr<Config> m_config;
    std::unique_ptr<Typer> m_typer;
    std::unique_ptr<QQuickView> m_view;

    // one entry per run: "arg|arg|... <stdin>"
    QStringList runs()
    {
        QFile f(m_log);
        if (!f.open(QIODevice::ReadOnly))
            return {};
        return QString::fromUtf8(f.readAll()).split('\n', Qt::SkipEmptyParts);
    }
    QStringList settle(Typer &typer)
    {
        [&] { QTRY_VERIFY(!typer.busy()); }();
        return runs();
    }
    void show(const QString &language, const QSize &size = {1040, 344})
    {
        m_view.reset();
        m_config = std::make_unique<Config>(dir.filePath("config.json"));
        m_config->set("ui.language", language);
        m_typer = std::make_unique<Typer>(m_wtype);
        m_view = std::make_unique<QQuickView>();
        m_view->engine()->addImageProvider("polaris", new ArtProvider);
        m_view->rootContext()->setContextProperty("Cfg", m_config.get());
        m_view->rootContext()->setContextProperty("Typer", m_typer.get());
        m_view->setResizeMode(QQuickView::SizeRootObjectToView);
        m_view->resize(size);
        m_view->loadFromModule("PolarisKeyboard", "Keyboard");
        QCOMPARE(m_view->status(), QQuickView::Ready);
        m_view->show();
        QVERIFY(QTest::qWaitForWindowExposed(m_view.get()));
        QTRY_COMPARE(m_view->rootObject()->size(), QSizeF(size));
        QTest::qWait(30);
    }
    static QQuickItem *findIn(QQuickItem *item, const QString &name)
    {
        if (item->objectName() == name && item->isVisible())
            return item;
        const auto children = item->childItems();
        for (auto *child : children)
            if (auto *found = findIn(child, name))
                return found;
        return nullptr;
    }
    QPoint centre(const QString &name)
    {
        QQuickItem *item = findIn(m_view->rootObject(), name);
        if (!item) {
            qWarning() << "no key" << name;
            return {-1, -1};
        }
        return item->mapToScene({item->width() / 2, item->height() / 2}).toPoint();
    }
    void click(const QString &name)
    {
        QTest::qWait(30); // rows are laid out with the next frame
        const QPoint p = centre(name);
        QVERIFY2(p.x() >= 0, qPrintable(name));
        // far enough apart not to be a double click
        QTest::mouseClick(m_view.get(), Qt::LeftButton, Qt::NoModifier, p, 600);
    }

private slots:
    void initTestCase()
    {
        m_wtype = dir.filePath("wtype");
        m_log = dir.filePath("wtype.log");
        QFile script(m_wtype);
        QVERIFY(script.open(QIODevice::WriteOnly));
        script.write("#!/bin/sh\n"
                     "args=; for a in \"$@\"; do args=\"$args$a|\"; done\n"
                     "input=$(cat)\n"
                     "[ \"$input\" = slow ] && sleep 0.3\n"
                     "printf '%s <%s> %s\\n' \"$args\" \"$input\" \"$LC_ALL\" >> \"$(dirname \"$0\")/wtype.log\"\n");
        script.setPermissions(QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner);
    }
    void init() { QFile::remove(m_log); }
    void cleanupTestCase() { m_view.reset(); }

    void textGoesThroughStdinNeverAsAnArgument()
    {
        Typer typer(m_wtype);
        typer.text("-M");
        typer.text("--help");
        typer.text("$(touch /tmp/pwned) `x` ; ž");
        typer.text("");
        QCOMPARE(settle(typer), (QStringList{"-| <-M> C.UTF-8", "-| <--help> C.UTF-8",
                                             "-| <$(touch /tmp/pwned) `x` ; ž> C.UTF-8"}));
    }
    void keysAreKnownNamesWithOptionalShift()
    {
        Typer typer(m_wtype);
        QVERIFY(typer.key("BackSpace"));
        QVERIFY(typer.key("Left", true));
        QVERIFY(!typer.key("XF86PowerOff"));
        QVERIFY(!typer.key("-M"));
        QCOMPARE(settle(typer), (QStringList{"-k|BackSpace| <> C.UTF-8", "-M|shift|-k|Left|-m|shift| <> C.UTF-8"}));
    }
    void runsOneAtATimeInOrder()
    {
        Typer typer(m_wtype);
        QSignalSpy idle(&typer, &Typer::idle);
        typer.text("slow");
        typer.text("b");
        typer.key("Return");
        QVERIFY(typer.busy());
        QTRY_COMPARE(idle.count(), 1);
        QCOMPARE(runs(), (QStringList{"-| <slow> C.UTF-8", "-| <b> C.UTF-8", "-k|Return| <> C.UTF-8"}));
    }
    void aMissingToolIsReportedAndDoesNotBlock()
    {
        Typer typer(dir.filePath("nothing-here"));
        QSignalSpy idle(&typer, &Typer::idle);
        typer.text("a");
        typer.text("b");
        QTRY_VERIFY(!typer.busy());
        QVERIFY(!typer.error().isEmpty());
        QTRY_VERIFY(idle.count() >= 1);
    }

    void mouseTypesLettersShiftAndKeys()
    {
        show("cs");
        click("char:q");
        click("char:z");
        click("key:shift");
        click("char:a");
        click("key:Left");
        click("key:shift");
        click("char:-");
        click("key:space");
        click("key:BackSpace");
        click("key:Return");
        click("key:Up");
        click("key:Down");
        click("key:Right");
        QCOMPARE(settle(*m_typer),
                 (QStringList{"-| <q> C.UTF-8", "-| <z> C.UTF-8", "-| <A> C.UTF-8",
                              "-M|shift|-k|Left|-m|shift| <> C.UTF-8", "-| <-> C.UTF-8", "-| < > C.UTF-8",
                              "-k|BackSpace| <> C.UTF-8", "-k|Return| <> C.UTF-8", "-k|Up| <> C.UTF-8",
                              "-k|Down| <> C.UTF-8", "-k|Right| <> C.UTF-8"}));
    }
    void czechAndEnglishLayouts()
    {
        show("cs");
        const qreal zCzech = centre("char:z").y(), yCzech = centre("char:y").y();
        QVERIFY(zCzech < yCzech); // QWERTZ
        click("key:language");
        QVERIFY(centre("char:y").y() < centre("char:z").y()); // QWERTY
        show("en");
        QVERIFY(centre("char:y").y() < centre("char:z").y());
    }
    void everyCharacterIsReachableAndInside_data()
    {
        QTest::addColumn<QString>("language");
        QTest::addColumn<QSize>("size");
        QTest::newRow("cs 640x360 screen") << "cs" << QSize(520, 172);
        QTest::newRow("cs 720p") << "cs" << QSize(1040, 344);
        QTest::newRow("en 4k") << "en" << QSize(3120, 1032);
    }
    void everyCharacterIsReachableAndInside()
    {
        QFETCH(QString, language);
        QFETCH(QSize, size);
        show(language, size);
        QString wanted = "abcdefghijklmnopqrstuvwxyz0123456789!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~";
        if (language == "cs")
            wanted += "ěščřžýáíéůúďťňó";
        QString missing = wanted;
        const QRectF window(QPointF(0, 0), QSizeF(size));
        for (const char *layer : {"abc", "accents", "symbols"}) {
            m_view->rootObject()->setProperty("keyLayer", layer);
            QTest::qWait(30);
            const QStringList rows = m_view->rootObject()->property("rows").toStringList();
            for (const QString &row : rows) {
                for (const QChar c : row) {
                    QQuickItem *item = findIn(m_view->rootObject(), QString("char:") + c);
                    QVERIFY2(item, qPrintable(QString(c)));
                    const QRectF box = item->mapRectToScene({0, 0, item->width(), item->height()});
                    QVERIFY2(window.contains(box), qPrintable(QString(c)));
                    missing.remove(c);
                }
            }
            for (const char *name : {"shift", "accents", "symbols", "language", "space", "close", "BackSpace",
                                     "Return", "Left", "Right", "Up", "Down"}) {
                QQuickItem *item = findIn(m_view->rootObject(), QString("key:") + name);
                QVERIFY2(item, name);
                QVERIFY2(window.contains(item->mapRectToScene({0, 0, item->width(), item->height()})), name);
            }
        }
        QCOMPARE(missing, QString());
    }
    void diacriticsAndSymbolLayers()
    {
        show("cs");
        click("key:accents");
        click("char:ř");
        click("key:shift");
        click("char:č");
        click("char:ß");
        click("key:symbols");
        click("char:\\");
        click("key:symbols");
        click("char:m");
        QCOMPARE(settle(*m_typer), (QStringList{"-| <ř> C.UTF-8", "-| <Č> C.UTF-8", "-| <ß> C.UTF-8",
                                                "-| <\\> C.UTF-8", "-| <M> C.UTF-8"}));
    }
    void holdingBackspaceRepeats()
    {
        show("en");
        const QPoint p = centre("key:BackSpace");
        QTest::mousePress(m_view.get(), Qt::LeftButton, Qt::NoModifier, p, 600);
        QTest::qWait(900);
        QTest::mouseRelease(m_view.get(), Qt::LeftButton, Qt::NoModifier, p);
        const int count = settle(*m_typer).size();
        QVERIFY2(count >= 3, qPrintable(QString::number(count)));
        QTest::qWait(300);
        QCOMPARE(settle(*m_typer).size(), count);
    }
    void quickTapsAllCount()
    {
        show("en");
        const QPoint p = centre("char:o");
        QTest::mouseClick(m_view.get(), Qt::LeftButton, Qt::NoModifier, p, 600);
        QTest::mouseClick(m_view.get(), Qt::LeftButton, Qt::NoModifier, p, 20);
        QCOMPARE(settle(*m_typer).size(), 2);
    }
    void touchTypes()
    {
        show("en");
        auto *screen = QTest::createTouchDevice();
        const QPoint p = centre("char:w");
        QTest::touchEvent(m_view.get(), screen).press(0, p);
        QTest::touchEvent(m_view.get(), screen).release(0, p);
        QCOMPARE(settle(*m_typer), QStringList{"-| <w> C.UTF-8"});
    }
    void closeKeyAsksToClose()
    {
        show("en");
        QSignalSpy close(m_view->rootObject(), SIGNAL(closeRequested()));
        click("key:close");
        QCOMPARE(close.count(), 1);
    }

    void secondStartClosesTheFirst()
    {
        auto first = std::make_unique<SingleInstance>();
        QVERIFY(first->claim(dir.path()));
        QSignalSpy close(first.get(), &SingleInstance::closeRequested);
        SingleInstance second;
        QVERIFY(!second.claim(dir.path()));
        QTRY_COMPARE(close.count(), 1);
        first.reset();
        SingleInstance third;
        QVERIFY(third.claim(dir.path()));
    }
    void leavesWhenTheShellComesToTheFront()
    {
        auto windows = [](bool homeActive) {
            return QJsonArray{QJsonObject{{"id", 1}, {"home", true}, {"active", homeActive}},
                              QJsonObject{{"id", 2}, {"home", false}, {"active", !homeActive}}};
        };
        FakeCompositor fake;
        fake.windows = windows(false);
        QVERIFY(fake.listen(dir.filePath("k.sock")));
        CompositorClient client(dir.filePath("k.sock"));
        ShellWatcher watcher(&client);
        QSignalSpy leave(&watcher, &ShellWatcher::leave);
        client.start();
        QTRY_COMPARE(client.windows().size(), 2);
        QCOMPARE(leave.count(), 0);
        fake.event({{"event", "overview"}, {"from", 2}});
        QTRY_COMPARE(leave.count(), 1);
        fake.event({{"event", "home"}});
        fake.event({{"event", "menu"}});
        QTRY_COMPARE(leave.count(), 3);
        fake.event({{"event", "windows"}, {"windows", windows(true)}});
        QTRY_COMPARE(leave.count(), 4);
    }
    void staysWhenStartedOverTheShell()
    {
        FakeCompositor fake;
        fake.windows = {QJsonObject{{"id", 1}, {"home", true}, {"active", true}}};
        QVERIFY(fake.listen(dir.filePath("l.sock")));
        CompositorClient client(dir.filePath("l.sock"));
        ShellWatcher watcher(&client);
        QSignalSpy leave(&watcher, &ShellWatcher::leave);
        client.start();
        QTRY_COMPARE(client.windows().size(), 1);
        QTest::qWait(100);
        QCOMPARE(leave.count(), 0);
    }
};

QTEST_MAIN(TstKeyboard)
#include "tst_keyboard.moc"
