#include <QtTest>
#include <QTemporaryDir>
#include "compositor.h"
#include "config.h"
#include "display.h"
#include "fakecompositor.h"

class TstIpc : public QObject {
    Q_OBJECT
    QTemporaryDir dir;
private slots:
    void socketPathPrefersEnv()
    {
        qputenv("POLARIS_SOCKET", "/tmp/a.sock");
        QCOMPARE(CompositorClient::defaultSocketPath(), "/tmp/a.sock");
        qunsetenv("POLARIS_SOCKET");
        qputenv("XDG_RUNTIME_DIR", "/tmp/rt");
        QCOMPARE(CompositorClient::defaultSocketPath(), "/tmp/rt/polaris-compositor.sock");
    }
    void absentSocketIsHarmless()
    {
        CompositorClient c(dir.filePath("none.sock"));
        c.start();
        QVERIFY(!c.connected());
        bool called = false;
        QJsonObject reply;
        c.request({{"cmd", "home"}}, [&](const QJsonObject &r) { called = true; reply = r; });
        QTRY_VERIFY(called);
        QCOMPARE(reply["ok"].toBool(), false);
    }
    void subscribesAndReadsState()
    {
        FakeCompositor f;
        f.windows = {QJsonObject{{"id", 1}, {"app_id", "polaris-shell"}, {"home", true}},
                     QJsonObject{{"id", 2}, {"app_id", "polaris-netflix"}, {"title", "Netflix"}}};
        QVERIFY(f.listen(dir.filePath("a.sock")));
        CompositorClient c(dir.filePath("a.sock"));
        c.start();
        QTRY_VERIFY(c.connected());
        QTRY_COMPARE(c.windows().size(), 2);
        QTRY_COMPARE(c.outputSize(), QSize(1920, 1080));
        QVERIFY(f.commands().contains("subscribe"));
    }
    void deliversEvents()
    {
        FakeCompositor f;
        QVERIFY(f.listen(dir.filePath("b.sock")));
        CompositorClient c(dir.filePath("b.sock"));
        c.start();
        QTRY_VERIFY(f.commands().contains("list_windows"));
        QSignalSpy home(&c, &CompositorClient::homeRequested), menu(&c, &CompositorClient::menuRequested);
        f.event({{"event", "home"}});
        f.event({{"event", "menu"}});
        f.event({{"event", "windows"}, {"windows", QJsonArray{QJsonObject{{"id", 7}}}}});
        QTRY_COMPARE(home.count(), 1);
        QTRY_COMPARE(menu.count(), 1);
        QTRY_COMPARE(c.windows().size(), 1);
    }
    void overviewEventAndLastApplication()
    {
        auto windows = [](int active, bool netflix = true) {
            QJsonArray a{QJsonObject{{"id", 1}, {"app_id", "polaris-shell"}, {"home", true}, {"active", active == 1}}};
            if (netflix)
                a << QJsonObject{{"id", 2}, {"app_id", "polaris-netflix"}, {"active", active == 2}};
            a << QJsonObject{{"id", 3}, {"app_id", "polaris-spotify"}, {"active", active == 3}};
            return a;
        };
        FakeCompositor f;
        f.windows = windows(2);
        QVERIFY(f.listen(dir.filePath("o.sock")));
        CompositorClient c(dir.filePath("o.sock"));
        c.start();
        QTRY_COMPARE(c.windows().size(), 3);
        QCOMPARE(c.lastApp(), 2);
        QSignalSpy overview(&c, &CompositorClient::overviewRequested);
        f.event({{"event", "windows"}, {"windows", windows(1)}});
        f.event({{"event", "overview"}, {"from", 2}});
        f.event({{"event", "overview"}, {"from", QJsonValue::Null}});
        QTRY_COMPARE(overview.count(), 2);
        QCOMPARE(overview.at(0).at(0).toInt(), 2);
        QCOMPARE(overview.at(1).at(0).toInt(), 0);
        QCOMPARE(c.lastApp(), 2); // the shell is not an application
        f.event({{"event", "windows"}, {"windows", windows(3)}});
        QTRY_COMPARE(c.lastApp(), 3);
        f.event({{"event", "windows"}, {"windows", windows(2)}});
        QTRY_COMPARE(c.lastApp(), 2);
        // closed: back to the one used before it
        f.event({{"event", "windows"}, {"windows", windows(1, false)}});
        QTRY_COMPARE(c.lastApp(), 3);
        f.event({{"event", "windows"}, {"windows", QJsonArray{QJsonObject{{"id", 1}, {"home", true}}}}});
        QTRY_COMPARE(c.lastApp(), 0);
    }
    void repliesMatchRequestOrderWithEventsInterleaved()
    {
        FakeCompositor f;
        QVERIFY(f.listen(dir.filePath("c.sock")));
        CompositorClient c(dir.filePath("c.sock"));
        c.start();
        QTRY_VERIFY(c.connected());
        QList<bool> oks;
        c.request({{"cmd", "close"}, {"id", 99}}, [&](const QJsonObject &r) { oks << r["ok"].toBool(); });
        f.event({{"event", "home"}});
        c.request({{"cmd", "home"}}, [&](const QJsonObject &r) { oks << r["ok"].toBool(); });
        QTRY_COMPARE(oks, (QList<bool>{false, true}));
    }
    void reconnects()
    {
        const auto p = dir.filePath("d.sock");
        CompositorClient c(p);
        c.setRetryInterval(30);
        c.start();
        FakeCompositor f;
        QVERIFY(f.listen(p));
        QTRY_VERIFY(c.connected());
    }

    void clampKeepsMinimumInnerArea()
    {
        QCOMPARE(PictureControl::clampSide("left", 5000, {{"right", 100}}, QSize(1920, 1080)), 1920 - 640 - 100);
        QCOMPARE(PictureControl::clampSide("top", 5000, {{"bottom", 0}}, QSize(1920, 1080)), 1080 - 360);
        QCOMPARE(PictureControl::clampSide("top", -3, {}, QSize(1920, 1080)), 0);
        QCOMPARE(PictureControl::clampSide("top", 500, {}, QSize(3840, 2160)), 500);
        QCOMPARE(PictureControl::clampSide("top", 10, {}, QSize(640, 360)), 0);
    }
    void overscanGoesToCompositorAndConfig()
    {
        FakeCompositor f;
        QVERIFY(f.listen(dir.filePath("e.sock")));
        CompositorClient c(dir.filePath("e.sock"));
        c.start();
        Config cfg(dir.filePath("e/config.json"));
        PictureControl d(&cfg, &c, dir.filePath("cache"));
        QTRY_COMPARE(c.outputSize(), QSize(1920, 1080));
        d.adjust("top", 10);
        d.adjust("top", 1);
        d.adjust("left", -5);
        QCOMPARE(cfg.value("overscan.top").toInt(), 11);
        QCOMPARE(cfg.value("overscan.left").toInt(), 0);
        QTRY_COMPARE(f.overscan["top"].toInt(), 11);
        d.adjustAll(10);
        QTRY_COMPARE(f.overscan["right"].toInt(), 10);
        QCOMPARE(cfg.value("overscan.top").toInt(), 21);
        d.reset();
        QTRY_COMPARE(f.overscan["top"].toInt(), 0);
        d.setCalibration(true);
        QTRY_VERIFY(f.calibration);
    }
    void overscanWorksWithoutCompositor()
    {
        CompositorClient c(dir.filePath("nope.sock"));
        c.start();
        Config cfg(dir.filePath("f/config.json"));
        PictureControl d(&cfg, &c, dir.filePath("cache"));
        d.setFallbackOutput(QSize(1280, 720));
        d.adjust("bottom", 10000);
        QCOMPARE(cfg.value("overscan.bottom").toInt(), 360);
        d.restore({{"top", 4}, {"right", 5}, {"bottom", 6}, {"left", 7}});
        QCOMPARE(cfg.value("overscan.left").toInt(), 7);
        QCOMPARE(cfg.value("overscan.bottom").toInt(), 6);
        d.setCalibration(true);
        QVERIFY(!d.calibration());
    }
    void blurSurroundRendersPng()
    {
        FakeCompositor f;
        QVERIFY(f.listen(dir.filePath("g.sock")));
        CompositorClient c(dir.filePath("g.sock"));
        c.start();
        Config cfg(dir.filePath("g/config.json"));
        PictureControl d(&cfg, &c, dir.filePath("cacheg"));
        QTRY_VERIFY(c.connected());
        d.setSurroundMode("blur");
        const auto img = cfg.value("surround.image").toString();
        QVERIFY(QFile::exists(img));
        QVERIFY(!QImage(img).isNull());
        QTRY_VERIFY(f.commands().contains("set_surround"));
        QTRY_COMPARE(f.requests.last()["image"].toString(), img);
        cfg.set("ui.wallpaper", "lagoon");
        const auto img2 = cfg.value("surround.image").toString();
        QVERIFY(img2 != img);
        QVERIFY(QFile::exists(img2));
        QVERIFY(!QFile::exists(img));
    }
};
QTEST_MAIN(TstIpc)
#include "tst_ipc.moc"
