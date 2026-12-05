#include <QtTest>
#include <QTemporaryDir>
#include <QJsonDocument>
#include <QJsonObject>
#include "config.h"

class TstConfig : public QObject {
    Q_OBJECT
    QTemporaryDir dir;
    int n = 0;
    QString path() { return dir.filePath(QStringLiteral("c%1/polaris/config.json").arg(++n)); }
    static void write(const QString &p, const QByteArray &data)
    {
        QDir().mkpath(QFileInfo(p).path());
        QFile f(p);
        QVERIFY(f.open(QIODevice::WriteOnly));
        f.write(data);
    }
    static QJsonObject read(const QString &p)
    {
        QFile f(p);
        if (!f.open(QIODevice::ReadOnly))
            return {};
        return QJsonDocument::fromJson(f.readAll()).object();
    }
private slots:
    void hotCorner()
    {
        QTemporaryDir d;
        const QString path = d.filePath("config.json");
        Config c(path);
        QCOMPARE(c.value("ui.hotCorner").toString(), "top-left");
        QVERIFY(c.set("ui.hotCorner", "top-right"));
        QVERIFY(!c.set("ui.hotCorner", "bottom"));
        QVERIFY(!c.set("ui.hotCorner", 1));
        QCOMPARE(Config(path).value("ui.hotCorner").toString(), "top-right");
        QVERIFY(c.set("ui.hotCorner", "off"));
        QCOMPARE(c.ui().value("hotCorner").toString(), "off");
    }
    void missingFileGivesDefaults()
    {
        Config c(path());
        QCOMPARE(c.value("ui.wallpaper").toString(), "graphite");
        QCOMPARE(c.value("ui.language").toString(), "cs");
        QCOMPARE(c.value("ui.accent").toString(), "#4f8cff");
        QCOMPARE(c.value("overscan.top").toInt(), 0);
        QCOMPARE(c.value("remote.port").toInt(), 8787);
        QCOMPARE(c.value("remote.phone").toBool(), false);
        QCOMPARE(c.value("experimental.cec").toBool(), false);
        QCOMPARE(c.value("experimental.cecPowerSync").toBool(), false);
        QCOMPARE(c.value("browser.adblock").toBool(), true);
    }
    void brokenJsonGivesDefaultsAndIsBackedUp()
    {
        const auto p = path();
        write(p, "{ not json");
        Config c(p);
        QCOMPARE(c.value("ui.tileSize").toString(), "medium");
        QVERIFY(c.set("ui.tileSize", "large"));
        QCOMPARE(read(p)["ui"].toObject()["tileSize"].toString(), "large");
        QVERIFY(QFile::exists(p + ".bad"));
    }
    void wrongTypesAndValuesFallBack()
    {
        const auto p = path();
        write(p, R"({"ui":{"wallpaper":"vitrina","accent":"red;","favorites":"x","tileSize":5},
                    "overscan":{"top":-4,"left":"9","right":900},"experimental":{"cec":"yes"},"browser":7})");
        Config c(p);
        QCOMPARE(c.value("ui.accent").toString(), "#4f8cff");
        QCOMPARE(c.value("ui.favorites").toList().size(), 0);
        QCOMPARE(c.value("ui.tileSize").toString(), "medium");
        QCOMPARE(c.value("overscan.top").toInt(), 0);
        QCOMPARE(c.value("overscan.left").toInt(), 0);
        QCOMPARE(c.value("overscan.right").toInt(), 900); // no artificial maximum
        QCOMPARE(c.value("experimental.cec").toBool(), false);
        QCOMPARE(c.value("browser.engine").toString(), "auto");
    }
    void preservesUnknownKeys()
    {
        const auto p = path();
        write(p, R"({"future":{"a":1},"ui":{"mystery":true,"tileSize":"large"}})");
        Config c(p);
        QVERIFY(c.set("ui.accent", "#ff5d7a"));
        const auto o = read(p);
        QCOMPARE(o["future"].toObject()["a"].toInt(), 1);
        QCOMPARE(o["ui"].toObject()["mystery"].toBool(), true);
        QCOMPARE(o["ui"].toObject()["tileSize"].toString(), "large");
        QCOMPARE(o["ui"].toObject()["accent"].toString(), "#ff5d7a");
    }
    void keepsExternalChangesMadeAfterLoad()
    {
        const auto p = path();
        write(p, "{}");
        Config c(p);
        write(p, R"({"other":5,"remote":{"port":9000}})");
        QVERIFY(c.set("ui.tileSize", "small"));
        QVERIFY(c.set("ui.scale", "huge"));
        QVERIFY(c.set("ui.theme", "light"));
        QVERIFY(c.set("ui.performance", "lite"));
        QCOMPARE(read(p)["ui"].toObject()["theme"].toString(), "light");
        QCOMPARE(read(p)["other"].toInt(), 5);
        QCOMPARE(c.value("remote.port").toInt(), 9000);
    }
    void rejectsInvalidSet()
    {
        const auto p = path();
        Config c(p);
        QVERIFY(!c.set("ui.tileSize", "huge"));
        QVERIFY(!c.set("ui.scale", "gigantic"));
        QVERIFY(!c.set("ui.theme", "sepia"));
        QVERIFY(!c.set("ui.performance", "turbo"));
        QVERIFY(!c.set("overscan.top", -1));
        QVERIFY(!c.set("nonsense.key", 1));
        QVERIFY(!QFile::exists(p));
    }
    void emitsChangedAndPersistsLists()
    {
        const auto p = path();
        Config c(p);
        QSignalSpy spy(&c, &Config::changed);
        QVERIFY(c.set("ui.favorites", QStringList{"netflix", "youtube"}));
        QCOMPARE(spy.count(), 1);
        Config again(p);
        QCOMPARE(again.value("ui.favorites").toStringList(), (QStringList{"netflix", "youtube"}));
    }
    void unwritableReportsError()
    {
        const auto file = dir.filePath("plainfile");
        write(file, "x");
        Config c(file + "/sub/config.json");
        QSignalSpy spy(&c, &Config::saveFailed);
        QVERIFY(!c.set("ui.tileSize", "large"));
        QCOMPARE(spy.count(), 1);
    }
    // the old choice between two home layouts is gone: files that still have it keep working
    void oldLayoutKeyIsHarmless()
    {
        for (const char *value : {"kino", "panel", "vitrina"}) {
            const auto p = path();
            const QJsonObject ui{{"layout", QString::fromLatin1(value)}, {"language", "en"}};
            write(p, QJsonDocument(QJsonObject{{"ui", ui}}).toJson());
            Config c(p);
            QCOMPARE(c.value("ui.language").toString(), "en");
            QVERIFY(!c.value("ui.layout").isValid());
            QVERIFY(!c.set("ui.layout", "kino"));
            QVERIFY(c.set("ui.tileSize", "large"));
            QCOMPARE(read(p)["ui"].toObject()["layout"].toString(), value);
        }
    }
    void deviceLanguageStandsInUntilTheUserChooses()
    {
        const auto p = path();
        Config c(p);
        QSignalSpy spy(&c, &Config::changed);
        c.setFallback("ui.language", "en");
        QCOMPARE(c.value("ui.language").toString(), "en");
        QCOMPARE(spy.count(), 1);
        QVERIFY(!QFile::exists(p));            // nothing is written for the user
        c.setFallback("ui.language", "de");    // not a language we have
        QCOMPARE(c.value("ui.language").toString(), "cs");
        c.setFallback("ui.language", "en");
        QVERIFY(c.set("ui.language", "cs"));
        QCOMPARE(c.value("ui.language").toString(), "cs");
        c.setFallback("ui.language", QVariant());
        QCOMPARE(c.value("ui.language").toString(), "cs");
    }
    void defaultPathUsesXdg()
    {
        const auto old = qgetenv("XDG_CONFIG_HOME");
        qputenv("XDG_CONFIG_HOME", "/tmp/xdgx");
        QCOMPARE(Config::defaultPath(), "/tmp/xdgx/polaris/config.json");
        qputenv("XDG_CONFIG_HOME", old);
    }
};
QTEST_GUILESS_MAIN(TstConfig)
#include "tst_config.moc"
