#include <QtTest>
#include "parsers.h"
#include "qr.h"
#include "system.h"

class TstSystem : public QObject {
    Q_OBJECT
private slots:
    void nmcliTerseSplitHandlesEscapes()
    {
        QCOMPARE(parsers::splitTerse(R"(*:Doma\: 5G:70:WPA2)"), (QStringList{"*", "Doma: 5G", "70", "WPA2"}));
        QCOMPARE(parsers::splitTerse(R"( :a\\b:1:)"), (QStringList{" ", "a\\b", "1", ""}));
    }
    void processorTimes()
    {
        quint64 busy = 0, total = 0;
        // idle and iowait are free time; guest time is already counted in user
        QVERIFY(parsers::cpuTimes("cpu  100 5 45 800 50 0 0 0 30 0\ncpu0 1 2 3 4\n", busy, total));
        QCOMPARE(busy, quint64(150));
        QCOMPARE(total, quint64(1000));
        QVERIFY(!parsers::cpuTimes("", busy, total));
        QVERIFY(!parsers::cpuTimes("intr 1 2 3 4 5", busy, total));
    }
    void memoryAndSwap()
    {
        const auto m = parsers::memory("MemTotal:  4096 kB\nMemFree:  100 kB\nMemAvailable:  1024 kB\n"
                                       "SwapTotal:  2048 kB\nSwapFree:  2000 kB\n");
        QCOMPARE(m["memoryTotal"].toLongLong(), 4096 * 1024LL);
        QCOMPARE(m["memoryUsed"].toLongLong(), 3072 * 1024LL);
        QCOMPARE(m["swapTotal"].toLongLong(), 2048 * 1024LL);
        QCOMPARE(m["swapUsed"].toLongLong(), 48 * 1024LL);
        QVERIFY(parsers::memory("nonsense").isEmpty());
    }
    void wifiListDeduplicatesAndSorts()
    {
        const auto l = parsers::wifiList(" :Soused:40:WPA2\n :Doma:55:WPA2\n*:Doma:50:WPA2\n ::90:WPA2\n :Kavarna:80:\n");
        QCOMPARE(l.size(), 3);
        QCOMPARE(l[0].toMap()["ssid"].toString(), "Doma");
        QCOMPARE(l[0].toMap()["active"].toBool(), true);
        QCOMPARE(l[0].toMap()["signal"].toInt(), 50); // the access point in use
        QCOMPARE(l[1].toMap()["ssid"].toString(), "Kavarna");
        QCOMPARE(l[1].toMap()["secured"].toBool(), false);
    }
    void savedNetworksAreMarked()
    {
        const auto l = parsers::markKnown(parsers::wifiList(R"( :Doma\: 5G:55:WPA2)" "\n" " :Jina:40:WPA2\n"),
                                          R"(Wired connection 1)" "\n" R"(Doma\: 5G)" "\n");
        QCOMPARE(l[0].toMap()["known"].toBool(), true);
        QCOMPARE(l[1].toMap()["known"].toBool(), false);
    }
    void bluetoothParsing()
    {
        const auto l = parsers::btDevices(
            "Device AA:BB:CC:DD:EE:FF JBL Flip\n[NEW] noise\nDevice 11:22:33:44:55:66 11-22-33-44-55-66\n",
            "Device AA:BB:CC:DD:EE:FF JBL Flip\n", "");
        QCOMPARE(l.size(), 2);
        QCOMPARE(l[0].toMap()["name"].toString(), "JBL Flip");
        QCOMPARE(l[0].toMap()["paired"].toBool(), true);
        QCOMPARE(l[0].toMap()["connected"].toBool(), false);
        QCOMPARE(l[1].toMap()["named"].toBool(), false);
        QVERIFY(parsers::btPowered("Controller X\n\tPowered: yes\n"));
        QVERIFY(!parsers::btPowered("\tPowered: no\n"));
        QVERIFY(parsers::isMac("AA:BB:CC:DD:EE:0f"));
        QVERIFY(!parsers::isMac("AA:BB:CC:DD:EE:FF; reboot"));
    }
    void wpctlParsing()
    {
        double v = 0;
        bool m = false;
        QVERIFY(parsers::volume("Volume: 0.45 [MUTED]\n", v, m));
        QCOMPARE(qRound(v * 100), 45);
        QVERIFY(m);
        QVERIFY(!parsers::volume("Could not connect", v, m));
        const QString status = QString::fromUtf8(
            "PipeWire 'pipewire-0'\nAudio\n ├─ Devices:\n │      40. Card [alsa]\n │  \n ├─ Sinks:\n"
            " │  *   49. Built-in Audio Analog Stereo   [vol: 0.40]\n │      52. TV HDMI [vol: 1.00 MUTED]\n │  \n"
            " ├─ Sources:\n │  *   50. Mic [vol: 1.00]\n\nVideo\n ├─ Sinks:\n │      70. Nope\n");
        const auto sinks = parsers::sinks(status);
        QCOMPARE(sinks.size(), 2);
        QCOMPARE(sinks[0].toMap()["id"].toInt(), 49);
        QCOMPARE(sinks[0].toMap()["name"].toString(), "Built-in Audio Analog Stereo");
        QCOMPARE(sinks[0].toMap()["isDefault"].toBool(), true);
        QCOMPARE(sinks[1].toMap()["name"].toString(), "TV HDMI");
    }
    void cardProfilesOfferTheHdmiOutput()
    {
        const auto cards = parsers::cardProfiles(R"([
          {"name":"alsa_card.pci","properties":{"device.description":"Built-in Audio"},"active_profile":"output:analog-stereo",
           "profiles":{"off":{"description":"Off","available":true},
                       "output:analog-stereo":{"description":"Analog Stereo Output","available":true},
                       "output:hdmi-stereo":{"description":"Digital Stereo (HDMI) Output","available":false}}},
          {"name":"alsa_card.usb","active_profile":"off",
           "profiles":{"off":{"description":"Off"},"pro-audio":{"description":"Pro Audio"}}}])");
        QCOMPARE(cards.size(), 1); // the second card has no real choice
        const auto card = cards[0].toMap();
        QCOMPARE(card["description"].toString(), "Built-in Audio");
        const auto profiles = card["profiles"].toList();
        QCOMPARE(profiles.size(), 2); // "off" is not offered
        QCOMPARE(profiles[0].toMap()["name"].toString(), "output:analog-stereo");
        QVERIFY(profiles[0].toMap()["active"].toBool());
        QCOMPARE(profiles[1].toMap()["name"].toString(), "output:hdmi-stereo");
        QVERIFY(!profiles[1].toMap()["available"].toBool());
        QVERIFY(parsers::cardProfiles("not json").isEmpty());
    }
    void hdmiOutputIsSwitchedOnOnce()
    {
        const auto cards = [](bool plugged, const QString &active) {
            return parsers::cardProfiles(QStringLiteral(R"([{"name":"alsa_card.pci","active_profile":"%1",
              "profiles":{"off":{"description":"Off","available":true},
                          "output:analog-stereo":{"description":"Analog","available":true},
                          "output:hdmi-stereo":{"description":"HDMI","available":%2},
                          "output:analog-stereo+output:hdmi-stereo":{"description":"Both","available":%2}}}])")
                                         .arg(active, plugged ? "true" : "false").toUtf8());
        };
        QSet<QString> applied;
        // nothing is plugged in: nothing to do
        QVERIFY(parsers::hdmiProfileToApply(cards(false, "output:analog-stereo"), applied).isEmpty());
        // plugged in: the profile that keeps the speakers wins, and only once
        auto pick = parsers::hdmiProfileToApply(cards(true, "output:analog-stereo"), applied);
        QCOMPARE(pick["card"].toString(), "alsa_card.pci");
        QCOMPARE(pick["profile"].toString(), "output:analog-stereo+output:hdmi-stereo");
        QVERIFY(parsers::hdmiProfileToApply(cards(true, "output:analog-stereo"), applied).isEmpty());
        // already on HDMI
        QSet<QString> fresh;
        QVERIFY(parsers::hdmiProfileToApply(cards(true, "output:hdmi-stereo"), fresh).isEmpty());
        // unplugged and plugged in again: switched again
        QVERIFY(parsers::hdmiProfileToApply(cards(false, "output:analog-stereo"), applied).isEmpty());
        QVERIFY(applied.isEmpty());
        QVERIFY(!parsers::hdmiProfileToApply(cards(true, "output:analog-stereo"), applied).isEmpty());
    }
    void missingToolsDegrade()
    {
        const auto old = qgetenv("PATH");
        qputenv("PATH", "/nonexistent");
        System s;
        s.wifiRefresh();
        s.btRefresh();
        s.audioRefresh();
        QTRY_VERIFY(!s.wifi()["busy"].toBool() && !s.bluetooth()["busy"].toBool() && !s.audio()["busy"].toBool());
        QCOMPARE(s.wifi()["available"].toBool(), false);
        QVERIFY(s.wifi()["error"].toString().contains("nmcli"));
        QVERIFY(s.bluetooth()["error"].toString().contains("bluetoothctl"));
        QVERIFY(s.audio()["error"].toString().contains("wpctl"));
        QSignalSpy spy(&s, &System::failed);
        s.power("poweroff");
        QTRY_COMPARE(spy.count(), 1);
        s.power("format-disk");
        QTest::qWait(100);
        QCOMPARE(spy.count(), 1);
        qputenv("PATH", old);
    }
    void destroyingWhileAToolRunsIsSafe()
    {
        const auto old = qgetenv("PATH");
        qputenv("PATH", QByteArray(SOURCE_DIR "/tests/slow-tools:") + old);
        auto *s = new System;
        s->wifiRefresh();
        QTest::qWait(100);
        delete s; // must not call back into the destroyed object
        qputenv("PATH", old);
    }
    void reedSolomonKnownVector()
    {
        // the widely published "HELLO WORLD" version 1-M example codewords
        const QByteArray data = QByteArray::fromHex("205b0b78d172dc4d4340ec11ec11ec11");
        QCOMPARE(qr::reedSolomon(data, 10).toHex(), QByteArray("c4232777ebd7e7e25d17"));
    }
    // Reads our symbol back with independently written decoding steps
    // (format info, unmasking, zig-zag order, RS check, byte-mode payload).
    void qrRoundTrip()
    {
        const QList<QByteArray> texts{"http://192.168.1.20:8787", "a", QByteArray(60, 'x'), QByteArray(106, 'q')};
        for (const QByteArray &text : texts) {
            const auto m = qr::encode(text);
            QVERIFY(!m.isEmpty());
            const int n = m.size();
            QCOMPARE((n - 17) % 4, 0);
            auto at = [&](int x, int y) { return m[y][x] == QLatin1Char('1') ? 1 : 0; };
            for (const QPoint o : {QPoint(0, 0), QPoint(n - 7, 0), QPoint(0, n - 7)})
                for (int y = 0; y < 7; ++y)
                    for (int x = 0; x < 7; ++x)
                        QCOMPARE(at(o.x() + x, o.y() + y),
                                 (x == 0 || x == 6 || y == 0 || y == 6 || (x >= 2 && x <= 4 && y >= 2 && y <= 4)) ? 1 : 0);
            int fmt = 0;
            const int fx[15] = {8, 8, 8, 8, 8, 8, 8, 8, 7, 5, 4, 3, 2, 1, 0};
            const int fy[15] = {0, 1, 2, 3, 4, 5, 7, 8, 8, 8, 8, 8, 8, 8, 8};
            for (int i = 0; i < 15; ++i)
                fmt |= at(fx[i], fy[i]) << i;
            fmt ^= 0x5412;
            QCOMPARE(fmt >> 13, 1); // error correction level L
            const int mask = (fmt >> 10) & 7;
            const int version = (n - 17) / 4;
            auto isFunction = [&](int x, int y) {
                if (x < 9 && y < 9) return true;
                if (x >= n - 8 && y < 9) return true;
                if (x < 9 && y >= n - 8) return true;
                if (x == 6 || y == 6) return true;
                const int a = n - 7;
                return version >= 2 && qAbs(x - a) <= 2 && qAbs(y - a) <= 2;
            };
            QList<int> bits;
            bool up = true;
            for (int right = n - 1; right > 0; right -= 2) {
                if (right == 6)
                    right = 5;
                for (int i = 0; i < n; ++i) {
                    const int y = up ? n - 1 - i : i;
                    for (int x : {right, right - 1}) {
                        if (isFunction(x, y))
                            continue;
                        const int r = y, c = x;
                        const bool inv[8] = {(r + c) % 2 == 0, r % 2 == 0, c % 3 == 0, (r + c) % 3 == 0,
                                             (r / 2 + c / 3) % 2 == 0, (r * c) % 2 + (r * c) % 3 == 0,
                                             ((r * c) % 2 + (r * c) % 3) % 2 == 0, ((r + c) % 2 + (r * c) % 3) % 2 == 0};
                        bits << (at(x, y) ^ int(inv[mask]));
                    }
                }
                up = !up;
            }
            const int dataLen[5] = {19, 34, 55, 80, 108}, ecLen[5] = {7, 10, 15, 20, 26};
            QByteArray cw;
            for (int i = 0; i < dataLen[version - 1] + ecLen[version - 1]; ++i) {
                int b = 0;
                for (int k = 0; k < 8; ++k)
                    b = b * 2 + bits[i * 8 + k];
                cw.append(char(b));
            }
            const QByteArray payload = cw.left(dataLen[version - 1]);
            QCOMPARE(qr::reedSolomon(payload, ecLen[version - 1]), cw.mid(dataLen[version - 1]));
            int pos = 0;
            auto take = [&](int count) {
                int v = 0;
                while (count--) {
                    v = v * 2 + ((uchar(payload[pos / 8]) >> (7 - pos % 8)) & 1);
                    ++pos;
                }
                return v;
            };
            QCOMPARE(take(4), 4);
            const int len = take(8);
            QByteArray got;
            for (int i = 0; i < len; ++i)
                got.append(char(take(8)));
            QCOMPARE(got, text);
        }
        QVERIFY(qr::encode(QByteArray(200, 'x')).isEmpty());
        QVERIFY(qr::encode({}).isEmpty());
    }
};
QTEST_GUILESS_MAIN(TstSystem)
#include "tst_system.moc"
