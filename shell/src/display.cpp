#include "display.h"

#include "art.h"
#include "compositor.h"
#include "config.h"

#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QFileInfo>
#include <QImage>
#include <QJsonObject>

static const char *const kSides[] = {"top", "right", "bottom", "left"};

PictureControl::PictureControl(Config *config, CompositorClient *compositor, const QString &cacheDir, QObject *parent)
    : QObject(parent), m_config(config), m_compositor(compositor), m_cacheDir(cacheDir), m_fallback(1920, 1080)
{
    connect(m_config, &Config::changed, this, &PictureControl::refreshBlur);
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
    refreshBlur();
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
    QVariantMap o = m_config->overscan();
    if (!o.contains(side))
        return;
    o[side] = clampSide(side, o[side].toInt() + delta, o, outputSize());
    apply(o);
}

void PictureControl::adjustAll(int delta)
{
    QVariantMap o = m_config->overscan();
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
    QVariantMap values;
    QJsonObject cmd{{"cmd", "set_overscan"}};
    for (const char *s : kSides) {
        values.insert(QStringLiteral("overscan.") + s, o.value(s).toInt());
        cmd.insert(s, o.value(s).toInt());
    }
    m_config->setMany(values);
    const int generation = ++m_generation;
    m_compositor->request(cmd, [this, generation](const QJsonObject &r) {
        // the compositor has the last word, unless a newer change is already under way
        if (generation != m_generation || !r.value("ok").toBool() || !r.contains("overscan"))
            return;
        const QJsonObject used = r.value("overscan").toObject();
        QVariantMap back;
        bool differs = false;
        for (const char *s : kSides) {
            const int v = used.value(s).toInt();
            back.insert(QStringLiteral("overscan.") + s, v);
            differs |= v != m_config->value(QStringLiteral("overscan.") + s).toInt();
        }
        if (differs)
            m_config->setMany(back);
    });
}

void PictureControl::setSurroundMode(const QString &mode)
{
    if (!m_config->set(QStringLiteral("surround.mode"), mode) && m_config->value("surround.mode") != mode)
        return;
    sendSurround();
}

void PictureControl::setSurroundColor(const QString &color)
{
    m_config->set(QStringLiteral("surround.color"), color);
    sendSurround();
}

void PictureControl::sendSurround()
{
    const QVariantMap s = m_config->surround();
    m_compositor->request({{"cmd", "set_surround"},
                           {"mode", s.value("mode").toString()},
                           {"color", s.value("color").toString()},
                           {"image", s.value("image").toString()}});
}

// The compositor cannot blur by itself: the shell hands it a pre-blurred wallpaper.
void PictureControl::refreshBlur()
{
    if (m_updating || m_config->value("surround.mode").toString() != QLatin1String("blur"))
        return;
    const QString custom = m_config->value("ui.wallpaperImage").toString();
    const QString name = m_config->value("ui.wallpaper").toString();
    const QSize size = outputSize().boundedTo(QSize(1280, 720));
    const QString key = QStringLiteral("%1|%2|%3|%4x%5").arg(name, custom,
        QString::number(QFileInfo(custom).lastModified().toSecsSinceEpoch()))
        .arg(size.width()).arg(size.height());
    const QString file = m_cacheDir + QStringLiteral("/surround-")
        + QString::fromLatin1(QCryptographicHash::hash(key.toUtf8(), QCryptographicHash::Sha1).toHex().left(12))
        + QStringLiteral(".png");
    if (m_config->value("surround.image").toString() == file && QFile::exists(file))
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
    m_updating = true;
    m_config->set(QStringLiteral("surround.image"), file);
    m_updating = false;
    sendSurround();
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
