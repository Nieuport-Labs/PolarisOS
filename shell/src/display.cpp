#include "display.h"

#include "accounts.h"
#include "art.h"
#include "compositor.h"
#include "config.h"

#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QImage>
#include <QJsonDocument>
#include <QRegularExpression>

static const char *const kSides[] = {"top", "right", "bottom", "left"};
static constexpr int kPersistDelay = 500; // wait for repeated presses to settle

PictureControl::PictureControl(Config *config, CompositorClient *compositor, const QString &cacheDir, QObject *parent)
    : QObject(parent), m_config(config), m_compositor(compositor), m_cacheDir(cacheDir), m_fallback(1920, 1080)
{
    m_delay.setSingleShot(true);
    m_delay.setInterval(kPersistDelay);
    connect(&m_delay, &QTimer::timeout, this, &PictureControl::flush);
    connect(m_config, &Config::changed, this, [this] {
        reload();
        refreshBlur();
    });
    connect(m_compositor, &CompositorClient::outputChanged, this, [this] {
        emit outputChanged();
        refreshBlur();
    });
    connect(m_compositor, &CompositorClient::connectedChanged, this, [this] {
        if (m_compositor->connected()) {
            refreshBlur();
            sendSurround();
        } else if (m_calibration) {
            m_calibration = false;
            emit calibrationChanged();
        }
    });
    connect(&m_watcher, &QFileSystemWatcher::fileChanged, this, [this] { readDevice(); });
    connect(&m_watcher, &QFileSystemWatcher::directoryChanged, this, [this] { readDevice(); });
    reload();
    refreshBlur();
}

QString PictureControl::defaultDevicePath()
{
    return qEnvironmentVariable("POLARIS_DEVICE_CONFIG", QStringLiteral("/var/lib/polaris/device.json"));
}

void PictureControl::setDevice(Accounts *accounts, const QString &devicePath)
{
    m_accounts = accounts;
    m_devicePath = devicePath;
    readDevice();
    refreshBlur();
}

bool PictureControl::shared() const
{
    return m_accounts && m_accounts->installed();
}

void PictureControl::watch()
{
    if (m_devicePath.isEmpty())
        return;
    // the service replaces the file by renaming, so the directory is watched too
    const QString dir = QFileInfo(m_devicePath).absolutePath();
    if (QDir(dir).exists() && !m_watcher.directories().contains(dir))
        m_watcher.addPath(dir);
    if (QFile::exists(m_devicePath) && !m_watcher.files().contains(m_devicePath))
        m_watcher.addPath(m_devicePath);
}

void PictureControl::readDevice()
{
    watch();
    QJsonObject device;
    QFile f(m_devicePath);
    if (!m_devicePath.isEmpty() && f.open(QIODevice::ReadOnly)) {
        const QJsonObject o = QJsonDocument::fromJson(f.read(1 << 20)).object();
        if (o.value("version").toInt() == 1)
            device = o;
    }
    // our own change is under way: the reply will tell the outcome
    if (busy())
        return;
    adopt(device);
}

void PictureControl::adopt(const QJsonObject &device)
{
    const QVariantMap oldOverscan = m_overscan, oldSurround = m_surround;
    m_device = device;
    const QString language = device.value("language").toString();
    const QString known = language == QLatin1String("cs") || language == QLatin1String("en") ? language : QString();
    reload();
    // changed by somebody else (also when the file appears for the first time)
    if (m_compositor->connected()) {
        if (m_overscan != oldOverscan)
            sendOverscan();
        if (m_surround != oldSurround)
            sendSurround();
    }
    if (known != m_deviceLanguage) {
        m_deviceLanguage = known;
        emit deviceLanguageChanged();
    }
}

// The effective values: each section of device.json replaces the one of config.json whole.
void PictureControl::reload()
{
    if (busy())
        return;
    QVariantMap overscan = m_config->overscan();
    QVariantMap surround = m_config->surround();
    if (m_device.value("overscan").isObject()) {
        const QJsonObject o = m_device.value("overscan").toObject();
        for (const char *s : kSides)
            overscan[s] = qMax(0, o.value(QLatin1String(s)).toInt());
    }
    if (m_device.value("surround").isObject()) {
        const QJsonObject o = m_device.value("surround").toObject();
        const QString mode = o.value("mode").toString();
        surround[QStringLiteral("mode")] = mode == QLatin1String("color") || mode == QLatin1String("blur")
            ? mode : QStringLiteral("black");
        surround[QStringLiteral("color")] = o.value("color").toString(QStringLiteral("#2a1d14"));
        surround[QStringLiteral("image")] = o.value("image").toString();
    }
    if (overscan == m_overscan && surround == m_surround)
        return;
    m_overscan = overscan;
    m_surround = surround;
    emit changed();
}

int PictureControl::clampSide(const QString &side, int value, const QVariantMap &others, const QSize &output)
{
    const bool vertical = side == QLatin1String("top") || side == QLatin1String("bottom");
    const QString opposite = side == QLatin1String("top") ? QStringLiteral("bottom")
        : side == QLatin1String("bottom") ? QStringLiteral("top")
        : side == QLatin1String("left") ? QStringLiteral("right") : QStringLiteral("left");
    const int room = (vertical ? output.height() - 360 : output.width() - 640) - others.value(opposite).toInt();
    return qBound(0, value, qMax(0, room));
}

QSize PictureControl::outputSize() const
{
    return m_compositor->outputSize().isEmpty() ? m_fallback : m_compositor->outputSize();
}

void PictureControl::adjust(const QString &side, int delta)
{
    QVariantMap o = m_overscan;
    if (!o.contains(side))
        return;
    o[side] = clampSide(side, o[side].toInt() + delta, o, outputSize());
    apply(o);
}

void PictureControl::adjustAll(int delta)
{
    QVariantMap o = m_overscan;
    for (const char *s : kSides)
        o[s] = clampSide(s, o[s].toInt() + delta, o, outputSize());
    apply(o);
}

void PictureControl::reset()
{
    apply({{"top", 0}, {"right", 0}, {"bottom", 0}, {"left", 0}});
}

void PictureControl::restore(const QVariantMap &overscan)
{
    QVariantMap o{{"top", 0}, {"right", 0}, {"bottom", 0}, {"left", 0}};
    for (const char *s : kSides)
        o[s] = clampSide(s, overscan.value(s).toInt(), o, outputSize());
    apply(o);
}

void PictureControl::apply(const QVariantMap &o)
{
    QJsonObject values;
    for (const char *s : kSides)
        values.insert(s, o.value(s).toInt());
    persist(QStringLiteral("overscan"), values);
    sendOverscan();
}

void PictureControl::sendOverscan()
{
    QJsonObject cmd{{"cmd", "set_overscan"}};
    for (const char *s : kSides)
        cmd.insert(s, m_overscan.value(s).toInt());
    const int generation = ++m_generation;
    m_compositor->request(cmd, [this, generation](const QJsonObject &r) {
        // the compositor has the last word, unless a newer change is already under way
        if (generation != m_generation || !r.value("ok").toBool() || !r.contains("overscan"))
            return;
        const QJsonObject used = r.value("overscan").toObject();
        QJsonObject back;
        bool differs = false;
        for (const char *s : kSides) {
            const int v = used.value(s).toInt();
            back.insert(s, v);
            differs |= v != m_overscan.value(s).toInt();
        }
        if (differs)
            persist(QStringLiteral("overscan"), back);
    });
}

// Takes over a change at once and stores it: later through the service, or now in config.json.
void PictureControl::persist(const QString &section, const QJsonObject &values)
{
    QVariantMap &target = section == QLatin1String("overscan") ? m_overscan : m_surround;
    for (auto it = values.begin(); it != values.end(); ++it)
        target.insert(it.key(), it.value().toVariant());
    emit changed();
    if (!shared()) {
        saveLocally(section, values);
        return;
    }
    QJsonObject pending = m_pending.value(section).toObject();
    for (auto it = values.begin(); it != values.end(); ++it)
        pending.insert(it.key(), it.value());
    m_pending.insert(section, pending);
    m_delay.start();
}

void PictureControl::saveLocally(const QString &section, const QJsonObject &values)
{
    QVariantMap changes;
    for (auto it = values.begin(); it != values.end(); ++it)
        changes.insert(section + QLatin1Char('.') + it.key(), it.value().toVariant());
    m_config->setMany(changes);
}

void PictureControl::flush()
{
    m_delay.stop();
    if (!shared() || m_pending.isEmpty())
        return;
    const QJsonObject sent = m_pending;
    m_pending = {};
    QVariantMap request = sent.toVariantMap();
    request.insert(QStringLiteral("op"), QStringLiteral("set_device"));
    ++m_inFlight;
    m_accounts->send(request, this, [this, sent](const QVariantMap &reply) {
        --m_inFlight;
        if (reply.value("ok").toBool()) {
            if (!busy())
                adopt(QJsonObject::fromVariantMap(reply.value("device").toMap()));
        } else if (reply.value("error").toString() == QLatin1String("unavailable")) {
            for (auto it = sent.begin(); it != sent.end(); ++it)
                saveLocally(it.key(), it.value().toObject());
        } else {
            emit failed(reply.value("text").toString());
            if (!busy()) { // back to what is stored
                m_overscan.clear();
                readDevice();
                sendOverscan();
                sendSurround();
            }
        }
    });
}

void PictureControl::setSurroundValue(const QString &key, const QString &value)
{
    persist(QStringLiteral("surround"), {{key, value}});
}

void PictureControl::setSurroundMode(const QString &mode)
{
    static const QStringList known{"black", "color", "blur"};
    if (!known.contains(mode))
        return;
    setSurroundValue(QStringLiteral("mode"), mode);
    if (mode == QLatin1String("blur")) {
        m_blurSource.clear();
        refreshBlur();
    }
    sendSurround();
}

void PictureControl::setSurroundColor(const QString &color)
{
    static const QRegularExpression hex(QStringLiteral("^#[0-9a-fA-F]{6}$"));
    if (!hex.match(color).hasMatch())
        return;
    setSurroundValue(QStringLiteral("color"), color);
    sendSurround();
}

void PictureControl::setDeviceLanguage(const QString &language)
{
    if (!shared() || language == m_deviceLanguage)
        return;
    m_accounts->send({{"op", "set_device"}, {"language", language}}, this, [this](const QVariantMap &reply) {
        if (reply.value("ok").toBool() && !busy())
            adopt(QJsonObject::fromVariantMap(reply.value("device").toMap()));
    });
}

void PictureControl::sendSurround()
{
    m_compositor->request({{"cmd", "set_surround"},
                           {"mode", m_surround.value("mode").toString()},
                           {"color", m_surround.value("color").toString()},
                           {"image", m_surround.value("image").toString()}});
}

// The compositor cannot blur by itself: the shell hands it a pre-blurred wallpaper.
void PictureControl::refreshBlur()
{
    if (m_updating || m_surround.value("mode").toString() != QLatin1String("blur"))
        return;
    const QString custom = m_config->value("ui.wallpaperImage").toString();
    const QString name = m_config->value("ui.wallpaper").toString();
    const QSize size = outputSize().boundedTo(QSize(1280, 720));
    const QString key = QStringLiteral("%1|%2|%3|%4x%5").arg(name, custom,
        QString::number(QFileInfo(custom).lastModified().toSecsSinceEpoch()))
        .arg(size.width()).arg(size.height());
    if (shared()) {
        // keep the picture the device already has until the user changes something here
        const bool exists = QFile::exists(m_surround.value("image").toString());
        if (exists && (m_blurSource.isEmpty() || m_blurSource == key)) {
            m_blurSource = key;
            return;
        }
        if (m_blurSource == key)
            return;
    }
    const QString file = m_cacheDir + QStringLiteral("/surround-")
        + QString::fromLatin1(QCryptographicHash::hash(key.toUtf8(), QCryptographicHash::Sha1).toHex().left(12))
        + QStringLiteral(".png");
    if (!shared() && m_surround.value("image").toString() == file && QFile::exists(file))
        return;

    QImage source;
    if (!custom.isEmpty())
        source = art::loadScaled(custom, size);
    if (source.isNull())
        source = art::wallpaper(name, size);
    if (!QDir().mkpath(m_cacheDir) || !art::blurred(source, size).save(file, "PNG"))
        return;
    const auto old = QDir(m_cacheDir).entryInfoList({QStringLiteral("surround-*.png")}, QDir::Files);
    for (const auto &info : old)
        if (info.absoluteFilePath() != QFileInfo(file).absoluteFilePath())
            QFile::remove(info.absoluteFilePath());
    m_blurSource = key;
    if (shared()) {
        uploadBlur(file);
        return;
    }
    m_updating = true;
    setSurroundValue(QStringLiteral("image"), file);
    m_updating = false;
    sendSurround();
}

// Other accounts and the login screen cannot read this user's cache: the service keeps a copy.
void PictureControl::uploadBlur(const QString &file)
{
    QFile f(file);
    if (!f.open(QIODevice::ReadOnly))
        return;
    flush(); // the mode has to be stored first
    ++m_inFlight;
    const QVariantMap request{{"op", "set_surround_image"},
                              {"image", QString::fromLatin1(f.readAll().toBase64())}};
    m_accounts->send(request, this, [this, file](const QVariantMap &reply) {
        --m_inFlight;
        if (reply.value("ok").toBool()) {
            if (!busy()) {
                adopt(QJsonObject::fromVariantMap(reply.value("device").toMap()));
                sendSurround();
            }
        } else if (reply.value("error").toString() == QLatin1String("unavailable")) {
            setSurroundValue(QStringLiteral("image"), file);
            m_delay.stop();
            m_pending = {};
            saveLocally(QStringLiteral("surround"), {{"image", file}});
            sendSurround();
        }
    });
}

void PictureControl::setCalibration(bool on)
{
    if (!m_compositor->connected())
        on = false;
    m_compositor->request({{"cmd", "set_calibration"}, {"enabled", on}});
    if (on != m_calibration) {
        m_calibration = on;
        emit calibrationChanged();
    }
}
