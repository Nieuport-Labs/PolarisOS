// Picture settings: overscan, surround and calibration. They apply to the whole device
// (device.json, written by the account service, see docs/ACCOUNTS.md section 9) and go to
// the compositor at once. Without an account service the user's config.json is used.
#pragma once
#include <QFileSystemWatcher>
#include <QJsonObject>
#include <QObject>
#include <QSize>
#include <QTimer>
#include <QVariantMap>

class Accounts;
class Config;
class CompositorClient;

class PictureControl : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool calibration READ calibration NOTIFY calibrationChanged)
    Q_PROPERTY(QSize outputSize READ outputSize NOTIFY outputChanged)
    // the effective values, whatever file they come from
    Q_PROPERTY(QVariantMap overscan READ overscan NOTIFY changed)
    Q_PROPERTY(QVariantMap surround READ surround NOTIFY changed)
    // language chosen for the whole device (device.json), "" when none
    Q_PROPERTY(QString deviceLanguage READ deviceLanguage NOTIFY deviceLanguageChanged)
public:
    PictureControl(Config *config, CompositorClient *compositor, const QString &cacheDir, QObject *parent = nullptr);

    // call once after construction; accounts may be null (no device settings are written then)
    void setDevice(Accounts *accounts, const QString &devicePath);
    static QString defaultDevicePath(); // $POLARIS_DEVICE_CONFIG or /var/lib/polaris/device.json

    // Largest value allowed for one side such that the inner area stays >= 640x360.
    static int clampSide(const QString &side, int value, const QVariantMap &others, const QSize &output);

    void setFallbackOutput(const QSize &s) { m_fallback = s; emit outputChanged(); }
    QSize outputSize() const;
    bool calibration() const { return m_calibration; }
    QVariantMap overscan() const { return m_overscan; }
    QVariantMap surround() const { return m_surround; }
    QString deviceLanguage() const { return m_deviceLanguage; }

    Q_INVOKABLE void adjust(const QString &side, int delta);
    Q_INVOKABLE void adjustAll(int delta);
    Q_INVOKABLE void reset();
    Q_INVOKABLE void restore(const QVariantMap &overscan);
    Q_INVOKABLE void setSurroundMode(const QString &mode);
    Q_INVOKABLE void setSurroundColor(const QString &color);
    Q_INVOKABLE void setCalibration(bool on);
    Q_INVOKABLE void setDeviceLanguage(const QString &language);
    // writes changes that are still waiting (used before the greeter exits)
    Q_INVOKABLE void flush();
    bool busy() const { return !m_pending.isEmpty() || m_inFlight > 0; }

signals:
    void calibrationChanged();
    void outputChanged();
    void changed();
    void deviceLanguageChanged();
    void failed(const QString &message);

private:
    bool shared() const; // changes belong in device.json
    void reload();
    void readDevice();
    void adopt(const QJsonObject &device);
    void apply(const QVariantMap &overscan);
    void sendOverscan();
    void sendSurround();
    void refreshBlur();
    void setSurroundValue(const QString &key, const QString &value);
    void persist(const QString &section, const QJsonObject &values);
    void saveLocally(const QString &section, const QJsonObject &values);
    void uploadBlur(const QString &file);
    void watch();

    Config *m_config;
    CompositorClient *m_compositor;
    Accounts *m_accounts = nullptr;
    QString m_cacheDir, m_devicePath;
    QSize m_fallback;
    QJsonObject m_device;       // last known content of device.json, empty if unusable
    QJsonObject m_pending;      // section -> changed values not yet sent to the service
    QVariantMap m_overscan, m_surround;
    QString m_deviceLanguage;
    QString m_blurSource;       // what the current blurred picture was made from
    QFileSystemWatcher m_watcher;
    QTimer m_delay;
    int m_inFlight = 0;
    bool m_calibration = false;
    bool m_updating = false;
    int m_generation = 0;
};
