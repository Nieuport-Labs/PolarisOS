// Wi-Fi, Bluetooth, audio and power through the usual system tools.
#pragma once
#include <QObject>
#include <QSet>
#include <QVariantMap>

class QProcess;
class QTimer;

class System : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap wifi READ wifi NOTIFY wifiChanged)
    Q_PROPERTY(QVariantMap bluetooth READ bluetooth NOTIFY bluetoothChanged)
    Q_PROPERTY(QVariantMap audio READ audio NOTIFY audioChanged)
    Q_PROPERTY(QString network READ network NOTIFY networkChanged)
public:
    explicit System(QObject *parent = nullptr);

    QVariantMap wifi() const { return m_wifi; }
    QVariantMap bluetooth() const { return m_bt; }
    QVariantMap audio() const { return m_audio; }

    // "wired" | "wifi" | "offline" | "unknown" (no NetworkManager)
    QString network() const { return m_network; }
    Q_INVOKABLE void networkRefresh();

    Q_INVOKABLE void wifiRefresh();
    Q_INVOKABLE void wifiSetEnabled(bool on);
    Q_INVOKABLE void wifiConnect(const QString &ssid, const QString &password);
    Q_INVOKABLE void wifiForget(const QString &ssid);

    Q_INVOKABLE void btRefresh();
    Q_INVOKABLE void btSetPowered(bool on);
    Q_INVOKABLE void btScan();
    Q_INVOKABLE void btAction(const QString &action, const QString &mac); // pair|connect|disconnect|remove

    Q_INVOKABLE void audioRefresh();
    Q_INVOKABLE void audioStep(int percent);
    Q_INVOKABLE void audioToggleMute();
    Q_INVOKABLE void audioSetDefault(int id);
    // a card shows its HDMI output only while its HDMI profile is the active one
    Q_INVOKABLE void audioSetProfile(const QString &card, const QString &profile);

    Q_INVOKABLE void power(const QString &action); // suspend|reboot|poweroff
    Q_INVOKABLE QVariantList about() const;
    // processor load, memory, swap and disk right now; "cpu" is -1 on the first call
    Q_INVOKABLE QVariantMap resources();

signals:
    void wifiChanged();
    void bluetoothChanged();
    void audioChanged();
    void networkChanged();
    void failed(const QString &message);
    // connecting failed; the UI may ask for the password again
    void wifiConnectFailed(const QString &ssid, const QString &message);

private:
    void patchWifi(const QVariantMap &p);
    void patchBt(const QVariantMap &p);
    void patchAudio(const QVariantMap &p);
    // switches a sound card to its HDMI output when a screen is plugged in (see parsers::hdmiProfileToApply)
    void watchHdmi();
    void applyHdmi();

    QSet<QString> m_autoHdmi;
    QTimer *m_hdmiDelay = nullptr;
    QProcess *m_audioEvents = nullptr;

    QVariantMap m_wifi, m_bt, m_audio;
    QString m_network = QStringLiteral("unknown");
    bool m_networkBusy = false;
    quint64 m_cpuBusy = 0, m_cpuTotal = 0; // the previous sample
};
