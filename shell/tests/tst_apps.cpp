#include <QtTest>
#include <QTemporaryDir>
#include "apps.h"
#include "config.h"

static const char *kList = R"([
 {"id":"netflix","name":"Netflix","kind":"web","category":"video","color":"#0b0b0d","textColor":"#e5383b","default":true,"installed":true,"web":{"url":"https:\/\/www.netflix.com"}},
 {"id":"youtube","name":"YouTube","kind":"web","category":"video","color":"#f4f4f4","textColor":"#c4122f","default":true,"installed":true,"web":{"url":"https:\/\/www.youtube.com/tv"}},
 {"id":"steam","name":"Steam","kind":"flatpak","category":"games","default":true,"installed":false},
 {"id":"twitch","name":"Twitch","kind":"web","category":"video","default":false,"installed":true},
 {"name":"broken"}, 5
])";

class TstApps : public QObject {
    Q_OBJECT
    QTemporaryDir dir;
    int n = 0;
    static QStringList ids(const QVariantList &l)
    {
        QStringList r;
        for (auto &v : l)
            r << v.toMap()["id"].toString();
        return r;
    }
    QString script(const QByteArray &body)
    {
        const auto p = dir.filePath(QStringLiteral("launch%1").arg(++n));
        QFile f(p);
        if (!f.open(QIODevice::WriteOnly))
            return {};
        f.write("#!/bin/sh\n" + body);
        f.close();
        f.setPermissions(QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner);
        return p;
    }
private slots:
    void parsesAndDefaultsMissingFields()
    {
        Config c(dir.filePath("a/config.json"));
        Apps a(&c, "unused");
        a.setListJson(kList);
        QCOMPARE(ids(a.all()), (QStringList{"netflix", "youtube", "steam", "twitch"}));
        const auto steam = a.app("steam");
        QCOMPARE(steam["color"].toString(), "#2a2f3b");
        QCOMPARE(steam["textColor"].toString(), "#ffffff");
        QCOMPARE(steam["installed"].toBool(), false);
    }
    void homeDefaultsThenFavorites()
    {
        Config c(dir.filePath("b/config.json"));
        Apps a(&c, "unused");
        a.setListJson(kList);
        QCOMPARE(ids(a.home()), (QStringList{"netflix", "youtube"}));
        a.addToHome("twitch");
        QCOMPARE(ids(a.home()), (QStringList{"netflix", "youtube", "twitch"}));
        QCOMPARE(c.value("ui.favorites").toStringList(), (QStringList{"netflix", "youtube", "twitch"}));
        QVERIFY(a.moveOnHome("twitch", -1));
        QCOMPARE(ids(a.home()), (QStringList{"netflix", "twitch", "youtube"}));
        QVERIFY(!a.moveOnHome("netflix", -1));
        a.moveToStart("youtube");
        QCOMPARE(ids(a.home()), (QStringList{"youtube", "netflix", "twitch"}));
        QVERIFY(a.removeFromHome("netflix"));
        QVERIFY(a.removeFromHome("twitch"));
        QVERIFY(!a.removeFromHome("youtube")); // the home screen never becomes empty
        QCOMPARE(ids(a.home()), (QStringList{"youtube"}));
    }
    void unknownFavoritesArePreserved()
    {
        Config c(dir.filePath("c/config.json"));
        c.set("ui.favorites", QStringList{"gone", "netflix", "twitch"});
        Apps a(&c, "unused");
        a.setListJson(kList);
        QCOMPARE(ids(a.home()), (QStringList{"netflix", "twitch"}));
        QVERIFY(a.moveOnHome("twitch", -1));
        QCOMPARE(ids(a.home()), (QStringList{"twitch", "netflix"}));
        QVERIFY(c.value("ui.favorites").toStringList().contains("gone"));
    }
    void recentIsSortedAndFiltered()
    {
        Config c(dir.filePath("d/config.json"));
        Apps a(&c, "unused");
        a.setListJson(kList);
        a.setRecentJson(R"([{"id":"youtube","lastUsed":10},{"id":"nothere","lastUsed":99},{"id":"netflix","lastUsed":20}])");
        QCOMPARE(ids(a.recent()), (QStringList{"netflix", "youtube"}));
        QCOMPARE(a.recent().first().toMap()["lastUsed"].toLongLong(), 20);
        a.setRecentJson("garbage");
        QCOMPARE(a.recent().size(), 0);
    }
    void oneEntryForEachService()
    {
        Config config;
        Apps apps(&config, "unused");
        const auto list = [&](bool native) {
            apps.setListJson(QByteArray(R"([
                {"id": "a-web", "family": "a", "kind": "web"},
                {"id": "other", "kind": "web"},
                {"id": "a-app", "family": "a", "kind": "flatpak", "installed": )")
                             + (native ? "true" : "false") + "}]");
            QStringList ids;
            for (const auto &v : apps.grouped(apps.all()))
                ids << v.toMap().value("id").toString();
            return ids;
        };
        QCOMPARE(list(false), QStringList({"a-web", "other"}));
        QCOMPARE(list(true), QStringList({"a-app", "other"}));
        QCOMPARE(apps.variants("a-app").size(), 1);
        QCOMPARE(apps.variants("a-app").first().toMap().value("id").toString(), "a-web");
        QVERIFY(apps.variants("other").isEmpty());
    }

    void matchesWindowsToApps()
    {
        Config c(dir.filePath("e/config.json"));
        Apps a(&c, "unused");
        a.setListJson(kList);
        QCOMPARE(a.appForWindow("polaris-netflix", "")["id"].toString(), "netflix");
        QCOMPARE(a.appForWindow("brave-www.youtube.com__tv-Default", "x")["id"].toString(), "youtube");
        QCOMPARE(a.appForWindow("chromium", "Twitch")["id"].toString(), "twitch");
        QVERIFY(a.appForWindow("foot", "terminal").isEmpty());
    }
    void refreshRunsTool()
    {
        const auto s = script("case \"$1\" in list) echo '[{\"id\":\"x\",\"name\":\"X\",\"installed\":true,\"default\":true}]';; "
                              "recent) echo '[{\"id\":\"x\",\"lastUsed\":5}]';; esac\n");
        Config c(dir.filePath("f/config.json"));
        Apps a(&c, s);
        a.refresh();
        QTRY_COMPARE(a.recent().size(), 1);
        QCOMPARE(a.all().size(), 1);
        QVERIFY(a.error().isEmpty());
        QTRY_VERIFY(a.loaded());
    }
    void missingToolIsReadable()
    {
        Config c(dir.filePath("g/config.json"));
        Apps a(&c, "/nonexistent/polaris-launch");
        a.refresh();
        QTRY_VERIFY(a.loaded());
        QVERIFY(a.error().contains("polaris-launch"));
    }
    void argumentsAreNotInterpretedByShell()
    {
        const auto out = dir.filePath("args");
        const auto s = script("[ \"$1\" = add ] && for x in \"$@\"; do echo \"$x\"; done >> " + out.toUtf8() + "\nexit 0\n");
        Config c(dir.filePath("h/config.json"));
        Apps a(&c, s);
        QSignalSpy spy(&a, &Apps::actionFinished);
        a.addCustom("My $(reboot) app", "https://example.org/?a=1&b=;ls", "#112233");
        QTRY_VERIFY(spy.count() >= 1);
        QFile f(out);
        QVERIFY(f.open(QIODevice::ReadOnly));
        const auto text = f.readAll();
        QVERIFY(text.contains("add\n--name\nMy $(reboot) app\n--url\nhttps://example.org/?a=1&b=;ls\n--color\n#112233\n"));
    }
    void failureReportsStderr()
    {
        const auto s = script("echo 'Flatpak is not available.' >&2; exit 3\n");
        Config c(dir.filePath("i/config.json"));
        Apps a(&c, s);
        a.setListJson(kList);
        QSignalSpy spy(&a, &Apps::actionFinished);
        a.install("steam");
        QVERIFY(a.busy().contains("steam"));
        QTRY_COMPARE(spy.count(), 1);
        QCOMPARE(spy[0][0].toString(), "install");
        QCOMPARE(spy[0][2].toBool(), false);
        QCOMPARE(spy[0][3].toString(), "Flatpak is not available.");
        QVERIFY(a.busy().isEmpty());
        a.launch("netflix");
        QTRY_COMPARE(spy.count(), 2);
        QCOMPARE(spy[1][0].toString(), "launch");
        QCOMPARE(spy[1][3].toString(), "Flatpak is not available.");
    }
    void urlNormalisation()
    {
        QCOMPARE(Apps::normaliseUrl("example.org"), "https://example.org");
        QCOMPARE(Apps::normaliseUrl(" http://a.cz/x "), "http://a.cz/x");
        QCOMPARE(Apps::normaliseUrl("file:///etc/passwd"), "");
        QCOMPARE(Apps::normaliseUrl("javascript:alert(1)"), "");
        QCOMPARE(Apps::normaliseUrl("nonsense"), "");
        QCOMPARE(Apps::normaliseUrl("localhost:8096"), "https://localhost:8096");
        QCOMPARE(Apps::normaliseUrl(""), "");
    }
};
QTEST_GUILESS_MAIN(TstApps)
#include "tst_apps.moc"
