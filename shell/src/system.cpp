#include "system.h"

#include "parsers.h"
#include "process.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QNetworkInterface>
#include <QProcess>
#include <QRegularExpression>
#include <QStorageInfo>
#include <QSysInfo>
#include <QThread>
#include <QTimer>

namespace {
const QString kNmcli = QStringLiteral("nmcli");
const QString kBt = QStringLiteral("bluetoothctl");
const QString kWpctl = QStringLiteral("wpctl");
const QString kSink = QStringLiteral("@DEFAULT_AUDIO_SINK@");

void patch(QVariantMap &target, const QVariantMap &p)
{
    for (auto it = p.begin(); it != p.end(); ++it)
        target.insert(it.key(), it.value());
}

QString readFile(const QString &path)
{
    QFile f(path);
    return f.open(QIODevice::ReadOnly) ? QString::fromUtf8(f.readAll()) : QString();
}
} // namespace

System::System(QObject *parent) : QObject(parent)
{
    m_wifi = {{"available", true}, {"enabled", false}, {"busy", false}, {"error", QString()},
              {"networks", QVariantList()}, {"connecting", QString()}};
    m_bt = {{"available", true}, {"powered", false}, {"busy", false}, {"scanning", false},
            {"error", QString()}, {"devices", QVariantList()}};
    m_audio = {{"available", true}, {"busy", false}, {"error", QString()}, {"volume", 0},
               {"muted", false}, {"sinks", QVariantList()}, {"cards", QVariantList()}};
    watchHdmi();
}

void System::watchHdmi()
{
    // Event-driven: `pactl subscribe` reports card changes (an HDMI cable plugged in, the TV woken up).
    // They come in bursts, so the check waits a moment after the last one.
    m_hdmiDelay = new QTimer(this);
    m_hdmiDelay->setSingleShot(true);
    m_hdmiDelay->setInterval(1000);
    connect(m_hdmiDelay, &QTimer::timeout, this, &System::applyHdmi);
    if (qEnvironmentVariableIsSet("POLARIS_NO_AUDIO_WATCH"))
        return;
    m_audioEvents = new QProcess(this);
    m_audioEvents->setProgram(QStringLiteral("pactl"));
    m_audioEvents->setArguments({QStringLiteral("subscribe")});
    connect(m_audioEvents, &QProcess::readyReadStandardOutput, this, [this] {
        const QByteArray out = m_audioEvents->readAllStandardOutput();
        if (out.contains(" on card ") || out.contains(" on server"))
            m_hdmiDelay->start();
    });
    m_audioEvents->start();
    QTimer::singleShot(4000, this, &System::applyHdmi); // what was plugged in before the shell started
}

void System::applyHdmi()
{
    proc::run(this, QStringLiteral("pactl"), {"-f", "json", "list", "cards"}, [this](const proc::Result &c) {
        if (!c.ok())
            return;
        const QVariantMap pick = parsers::hdmiProfileToApply(parsers::cardProfiles(c.out.toUtf8()), m_autoHdmi);
        if (pick.isEmpty())
            return;
        proc::run(this, QStringLiteral("pactl"),
                  {"set-card-profile", pick.value("card").toString(), pick.value("profile").toString()},
                  [this](const proc::Result &) { QTimer::singleShot(600, this, [this] { audioRefresh(); }); }, 8000);
    }, 8000);
}

void System::patchWifi(const QVariantMap &p) { patch(m_wifi, p); emit wifiChanged(); }
void System::patchBt(const QVariantMap &p) { patch(m_bt, p); emit bluetoothChanged(); }
void System::patchAudio(const QVariantMap &p) { patch(m_audio, p); emit audioChanged(); }

void System::networkRefresh()
{
    if (m_networkBusy)
        return;
    m_networkBusy = true;
    proc::run(this, kNmcli, {"-t", "-f", "TYPE,STATE", "device"}, [this](const proc::Result &r) {
        m_networkBusy = false;
        const QString next = r.ok() ? parsers::networkKind(r.out) : QStringLiteral("unknown");
        if (next != m_network) {
            m_network = next;
            emit networkChanged();
        }
    }, 8000);
}

void System::wifiRefresh()
{
    patchWifi({{"busy", true}});
    proc::run(this, kNmcli, {"radio", "wifi"}, [this](const proc::Result &r) {
        if (!r.ok()) {
            patchWifi({{"busy", false}, {"available", false}, {"error", r.message()}, {"networks", QVariantList()}});
            return;
        }
        const bool on = r.out.trimmed() == QLatin1String("enabled");
        patchWifi({{"available", true}, {"enabled", on}, {"error", QString()}});
        if (!on) {
            patchWifi({{"busy", false}, {"networks", QVariantList()}});
            return;
        }
        proc::run(this, kNmcli, {"-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "auto"},
                  [this](const proc::Result &list) {
            if (!list.ok()) {
                patchWifi({{"busy", false}, {"error", list.message()}});
                return;
            }
            // mark the networks that already have a stored connection profile
            proc::run(this, kNmcli, {"-t", "-f", "NAME", "connection", "show"}, [this, list](const proc::Result &saved) {
                patchWifi({{"busy", false},
                           {"networks", parsers::markKnown(parsers::wifiList(list.out), saved.out)}});
            });
        }, 30000);
    });
}

void System::wifiSetEnabled(bool on)
{
    patchWifi({{"busy", true}});
    proc::run(this, kNmcli, {"radio", "wifi", on ? "on" : "off"}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        wifiRefresh();
    });
}

void System::wifiConnect(const QString &ssid, const QString &password)
{
    if (ssid.isEmpty())
        return;
    QStringList args{"--wait", "30", "device", "wifi", "connect", ssid};
    if (!password.isEmpty())
        args << "password" << password;
    patchWifi({{"busy", true}, {"connecting", ssid}});
    proc::run(this, kNmcli, args, [this, ssid](const proc::Result &r) {
        patchWifi({{"connecting", QString()}});
        networkRefresh();
        if (!r.ok())
            emit wifiConnectFailed(ssid, r.message());
        wifiRefresh();
    }, 45000);
}

void System::wifiForget(const QString &ssid)
{
    patchWifi({{"busy", true}});
    proc::run(this, kNmcli, {"connection", "delete", "id", ssid}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        wifiRefresh();
    });
}

void System::btRefresh()
{
    patchBt({{"busy", true}});
    proc::run(this, kBt, {"show"}, [this](const proc::Result &show) {
        if (!show.ok() || !show.out.contains(QLatin1String("Powered:"))) {
            const QString message = !show.started || show.timedOut
                ? show.message() : tr("No Bluetooth adapter was found.");
            patchBt({{"busy", false}, {"available", false}, {"powered", false}, {"error", message},
                     {"devices", QVariantList()}});
            return;
        }
        patchBt({{"available", true}, {"error", QString()}, {"powered", parsers::btPowered(show.out)}});
        proc::run(this, kBt, {"devices"}, [this](const proc::Result &all) {
            proc::run(this, kBt, {"devices", "Paired"}, [this, all](const proc::Result &paired) {
                proc::run(this, kBt, {"devices", "Connected"}, [this, all, paired](const proc::Result &connected) {
                    patchBt({{"busy", false},
                             {"devices", parsers::btDevices(all.out, paired.out, connected.out)}});
                }, 10000);
            }, 10000);
        }, 10000);
    }, 8000);
}

void System::btSetPowered(bool on)
{
    patchBt({{"busy", true}});
    proc::run(this, kBt, {"power", on ? "on" : "off"}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        btRefresh();
    }, 10000);
}

void System::btScan()
{
    if (m_bt.value("scanning").toBool())
        return;
    patchBt({{"scanning", true}});
    proc::run(this, kBt, {"--timeout", "12", "scan", "on"}, [this](const proc::Result &r) {
        patchBt({{"scanning", false}});
        if (!r.started)
            emit failed(r.message());
        btRefresh();
    }, 20000);
}

void System::btAction(const QString &action, const QString &mac)
{
    static const QStringList allowed{"pair", "connect", "disconnect", "remove"};
    if (!allowed.contains(action) || !parsers::isMac(mac))
        return;
    patchBt({{"busy", true}});
    QStringList args{action, mac};
    if (action == QLatin1String("pair"))
        args = {"--agent", "NoInputNoOutput", "pair", mac};
    proc::run(this, kBt, args, [this, action, mac](const proc::Result &r) {
        if (!r.ok()) {
            emit failed(r.message());
            btRefresh();
        } else if (action == QLatin1String("pair")) { // trust and connect right away
            proc::run(this, kBt, {"trust", mac}, [this, mac](const proc::Result &) {
                btAction("connect", mac);
            }, 10000);
        } else {
            btRefresh();
        }
    }, 40000);
}

void System::audioRefresh()
{
    patchAudio({{"busy", true}});
    proc::run(this, kWpctl, {"get-volume", kSink}, [this](const proc::Result &r) {
        double v = 0;
        bool muted = false;
        if (!r.ok() || !parsers::volume(r.out, v, muted)) {
            patchAudio({{"busy", false}, {"available", false}, {"error", r.message()}, {"sinks", QVariantList()}});
            return;
        }
        patchAudio({{"available", true}, {"error", QString()}, {"volume", qRound(v * 100)}, {"muted", muted}});
        proc::run(this, kWpctl, {"status"}, [this](const proc::Result &s) {
            patchAudio({{"busy", false}, {"sinks", parsers::sinks(s.out)}});
            proc::run(this, QStringLiteral("pactl"), {"-f", "json", "list", "cards"}, [this](const proc::Result &c) {
                patchAudio({{"cards", c.ok() ? parsers::cardProfiles(c.out.toUtf8()) : QVariantList()}});
            }, 8000);
        });
    }, 8000);
}

void System::audioStep(int percent)
{
    if (!m_audio.value("available").toBool())
        return;
    // optimistic value so that repeated presses add up before the tool answers
    const int next = qBound(0, m_audio.value("volume").toInt() + percent, 100);
    patchAudio({{"volume", next}, {"muted", false}});
    proc::run(this, kWpctl, {"set-mute", kSink, "0"}, [this](const proc::Result &) {
        proc::run(this, kWpctl,
                  {"set-volume", kSink, QString::number(m_audio.value("volume").toInt() / 100.0, 'f', 2)},
                  [this](const proc::Result &r) {
            if (!r.ok())
                emit failed(r.message());
        }, 8000);
    }, 8000);
}

void System::audioToggleMute()
{
    proc::run(this, kWpctl, {"set-mute", kSink, "toggle"}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        audioRefresh();
    }, 8000);
}

void System::audioSetDefault(int id)
{
    proc::run(this, kWpctl, {"set-default", QString::number(id)}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        audioRefresh();
    }, 8000);
}

void System::audioSetProfile(const QString &card, const QString &profile)
{
    proc::run(this, QStringLiteral("pactl"), {"set-card-profile", card, profile}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
        // the new outputs appear a moment later
        QTimer::singleShot(600, this, [this] { audioRefresh(); });
    }, 8000);
}

void System::power(const QString &action)
{
    static const QStringList allowed{"suspend", "reboot", "poweroff"};
    if (!allowed.contains(action))
        return;
    proc::run(this, QStringLiteral("systemctl"), {action}, [this](const proc::Result &r) {
        if (!r.ok())
            emit failed(r.message());
    });
}

QVariantMap System::resources()
{
    QVariantMap r = parsers::memory(readFile(QStringLiteral("/proc/meminfo")));
    quint64 busy = 0, total = 0;
    double load = -1;
    if (parsers::cpuTimes(readFile(QStringLiteral("/proc/stat")), busy, total)) {
        if (m_cpuTotal && total > m_cpuTotal && busy >= m_cpuBusy)
            load = qBound(0.0, double(busy - m_cpuBusy) / double(total - m_cpuTotal), 1.0);
        m_cpuBusy = busy;
        m_cpuTotal = total;
    }
    r.insert(QStringLiteral("cpu"), load);
    r.insert(QStringLiteral("cores"), QThread::idealThreadCount());
    static const QRegularExpression cpu(QStringLiteral("model name\\s*:\\s*([^\\n]+)"));
    r.insert(QStringLiteral("processor"), cpu.match(readFile(QStringLiteral("/proc/cpuinfo"))).captured(1));
    // applications, profiles and downloads all live under the home directory
    const QStorageInfo disk(QDir::homePath());
    if (disk.isValid()) {
        r.insert(QStringLiteral("diskTotal"), disk.bytesTotal());
        r.insert(QStringLiteral("diskFree"), disk.bytesAvailable());
    }
    // the live system keeps everything written to it in memory
    r.insert(QStringLiteral("live"), QFileInfo::exists(QStringLiteral("/run/archiso")));
    return r;
}

QVariantList System::about() const
{
    QVariantList r;
    auto add = [&r](const QString &label, const QString &value) {
        if (!value.isEmpty())
            r << QVariantMap{{"label", label}, {"value", value}};
    };
    add(tr("System"), QSysInfo::prettyProductName());
    add(tr("Kernel"), QSysInfo::kernelVersion());
    add(tr("Device name"), QSysInfo::machineHostName());
    static const QRegularExpression cpu(QStringLiteral("model name\\s*:\\s*([^\\n]+)"));
    add(tr("Processor"), cpu.match(readFile("/proc/cpuinfo")).captured(1));
    static const QRegularExpression memRe(QStringLiteral("MemTotal:\\s*(\\d+)"));
    const auto mem = memRe.match(readFile("/proc/meminfo"));
    if (mem.hasMatch())
        add(tr("Memory"), QStringLiteral("%1 GB").arg(mem.captured(1).toDouble() / 1048576.0, 0, 'f', 1));
    QStringList addresses;
    const auto all = QNetworkInterface::allAddresses();
    for (const auto &a : all)
        if (!a.isLoopback() && a.protocol() == QAbstractSocket::IPv4Protocol)
            addresses << a.toString();
    add(tr("IP address"), addresses.join(QStringLiteral(", ")));
    return r;
}
