#include <QtTest>
#include <QDirIterator>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>

#include "translator.h"

class TstI18n : public QObject {
    Q_OBJECT
    QJsonObject cs;
    QSet<QString> used;

    static QString read(const QString &path)
    {
        QFile f(path);
        return f.open(QIODevice::ReadOnly) ? QString::fromUtf8(f.readAll()) : QString();
    }
    static QStringList sources()
    {
        QStringList files;
        for (const char *dir : {"/qml", "/src", "/keyboard"}) {
            QDirIterator it(QStringLiteral(SOURCE_DIR) + dir, {"*.qml", "*.cpp"}, QDir::Files);
            while (it.hasNext())
                files << it.next();
        }
        return files;
    }
private slots:
    void initTestCase()
    {
        QJsonParseError error;
        cs = QJsonDocument::fromJson(read(SOURCE_DIR "/i18n/cs.json").toUtf8(), &error).object();
        QCOMPARE(error.error, QJsonParseError::NoError);
        const QRegularExpression call(QStringLiteral(
            "(?:\\bqsTr\\(|\\btr\\(|translate\\(\"Process\",\\s*)\"((?:[^\"\\\\]|\\\\.)*)\""));
        for (const auto &file : sources()) {
            auto it = call.globalMatch(read(file));
            while (it.hasNext())
                used << it.next().captured(1).replace("\\\"", "\"");
        }
        QVERIFY(used.size() > 100);
    }
    void everyStringHasCzech()
    {
        QStringList missing;
        for (const auto &s : std::as_const(used))
            if (cs.value(s).toString().isEmpty())
                missing << s;
        QVERIFY2(missing.isEmpty(), qPrintable(missing.join(" | ")));
    }
    void noStaleTranslations()
    {
        QStringList stale;
        for (auto it = cs.begin(); it != cs.end(); ++it)
            if (!used.contains(it.key()))
                stale << it.key();
        QVERIFY2(stale.isEmpty(), qPrintable(stale.join(" | ")));
    }
    void placeholdersMatch()
    {
        const QRegularExpression ph("%[1-9]");
        for (auto it = cs.begin(); it != cs.end(); ++it) {
            auto list = [&](const QString &s) {
                QStringList r;
                auto m = ph.globalMatch(s);
                while (m.hasNext())
                    r << m.next().captured();
                r.sort();
                return r;
            };
            QVERIFY2(list(it.key()) == list(it.value().toString()), qPrintable(it.key()));
        }
    }
    void productIsCalledPolarisOS()
    {
        QStringList files = sources();
        files << SOURCE_DIR "/i18n/cs.json" << SOURCE_DIR "/data/polaris-shell.desktop";
        for (const auto &file : files)
            QVERIFY2(!read(file).contains("Polaris TV"), qPrintable(file));
    }
    void translatorTranslatesAndFallsBack()
    {
        Translator t;
        QVERIFY(t.loadJson(SOURCE_DIR "/i18n/cs.json"));
        QCOMPARE(t.translate("any", "Settings"), QStringLiteral("Nastavení"));
        QVERIFY(t.translate("any", "No such string").isNull());
        QVERIFY(!Translator().loadJson("/nonexistent"));
    }
};
QTEST_GUILESS_MAIN(TstI18n)
#include "tst_i18n.moc"
