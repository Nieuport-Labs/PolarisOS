#include "config.h"

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QRegularExpression>
#include <QSaveFile>

#include <cmath>

namespace {

const QJsonObject &defaults()
{
    // ui.wallpaperImage is an addition to the contract: a custom picture that overrides ui.wallpaper
    static const QJsonObject d = QJsonDocument::fromJson(R"({
      "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0},
      "surround": {"mode": "black", "color": "#2a1d14", "image": ""},
      "ui": {"accent": "#4f8cff", "wallpaper": "graphite", "language": "cs",
             "favorites": [], "tileSize": "medium", "wallpaperImage": "", "hotCorner": "top-left",
             "scale": "medium", "theme": "dark", "performance": "full"},
      "browser": {"engine": "auto", "adblock": true, "adblockProvider": "builtin"},
      "remote": {"phone": false, "port": 8787},
      "experimental": {"cec": false, "cecPowerSync": false}
    })").object();
    return d;
}

// Returns an undefined value when v is not acceptable for the key.
QJsonValue checked(const QString &section, const QString &name, const QJsonValue &v)
{
    const QJsonValue bad(QJsonValue::Undefined);
    const QJsonValue def = defaults().value(section).toObject().value(name);
    if (def.isUndefined())
        return bad;
    const QString key = section + QLatin1Char('.') + name;

    static const QHash<QString, QStringList> choices{
        {"surround.mode", {"black", "color", "blur"}},
        {"ui.wallpaper", {"midnight", "lagoon", "graphite"}},
        {"ui.language", {"cs", "en"}},
        {"ui.tileSize", {"small", "medium", "large"}},
        {"ui.hotCorner", {"top-left", "top-right", "off"}},
        {"ui.scale", {"small", "medium", "large", "huge"}},
        {"ui.theme", {"dark", "light"}},
        {"ui.performance", {"full", "balanced", "lite"}},
        {"browser.engine", {"auto", "brave", "chromium"}},
        {"browser.adblockProvider", {"builtin", "ublock"}},
    };
    if (choices.contains(key))
        return v.isString() && choices[key].contains(v.toString()) ? v : bad;

    if (key == QLatin1String("ui.accent") || key == QLatin1String("surround.color")) {
        static const QRegularExpression hex(QStringLiteral("^#[0-9a-fA-F]{6}$"));
        return v.isString() && hex.match(v.toString()).hasMatch() ? v : bad;
    }
    if (def.isArray()) {
        if (!v.isArray())
            return bad;
        QJsonArray out;
        const QJsonArray in = v.toArray();
        for (const auto &e : in)
            if (e.isString() && !e.toString().isEmpty() && !out.contains(e))
                out.append(e);
        return out;
    }
    if (def.isDouble()) {
        if (!v.isDouble())
            return bad;
        const double d = v.toDouble();
        if (d != std::floor(d) || d < 0 || d > 1000000)
            return bad;
        if (key == QLatin1String("remote.port") && (d < 1 || d > 65535))
            return bad;
        return v;
    }
    return v.type() == def.type() ? v : bad;
}

} // namespace

Config::Config(const QString &path, QObject *parent) : QObject(parent), m_path(path)
{
    load();
}

QString Config::defaultPath()
{
    QString base = qEnvironmentVariable("XDG_CONFIG_HOME");
    if (base.isEmpty())
        base = QDir::homePath() + QStringLiteral("/.config");
    return base + QStringLiteral("/polaris/config.json");
}

bool Config::readDisk(QJsonObject &out) const
{
    QFile f(m_path);
    if (!f.open(QIODevice::ReadOnly))
        return false;
    QJsonParseError err;
    const auto doc = QJsonDocument::fromJson(f.readAll(), &err);
    if (err.error != QJsonParseError::NoError || !doc.isObject())
        return false;
    out = doc.object();
    return true;
}

void Config::load()
{
    QJsonObject o;
    m_raw = readDisk(o) ? o : QJsonObject();
    rebuild();
    emit changed();
}

void Config::rebuild()
{
    QVariantMap eff;
    for (auto s = defaults().begin(); s != defaults().end(); ++s) {
        const QJsonObject def = s.value().toObject();
        const QJsonObject user = m_raw.value(s.key()).toObject();
        QVariantMap sec;
        for (auto k = def.begin(); k != def.end(); ++k) {
            QJsonValue ok = checked(s.key(), k.key(), user.value(k.key()));
            const QString key = s.key() + QLatin1Char('.') + k.key();
            // a device wide value (the language) stands in for what the user has not set
            if (ok.isUndefined() && m_fallbacks.contains(key))
                ok = checked(s.key(), k.key(), QJsonValue::fromVariant(m_fallbacks.value(key)));
            sec.insert(k.key(), (ok.isUndefined() ? QJsonValue(k.value()) : ok).toVariant());
        }
        eff.insert(s.key(), sec);
    }
    m_effective = eff;
}

void Config::setFallback(const QString &key, const QVariant &value)
{
    if (m_fallbacks.value(key) == value)
        return;
    if (value.isValid())
        m_fallbacks.insert(key, value);
    else
        m_fallbacks.remove(key);
    rebuild();
    emit changed();
}

QVariant Config::value(const QString &key) const
{
    return section(key.section(QLatin1Char('.'), 0, 0)).value(key.section(QLatin1Char('.'), 1));
}

bool Config::set(const QString &key, const QVariant &value)
{
    return setMany({{key, value}});
}

bool Config::setMany(const QVariantMap &values)
{
    struct Change { QString section, name; QJsonValue value; };
    QList<Change> accepted;
    for (auto it = values.begin(); it != values.end(); ++it) {
        const QString s = it.key().section(QLatin1Char('.'), 0, 0);
        const QString n = it.key().section(QLatin1Char('.'), 1);
        const QVariant v = it.value();
        const QJsonValue json = v.metaType().id() == QMetaType::QStringList
            ? QJsonValue(QJsonArray::fromStringList(v.toStringList()))
            : QJsonValue::fromVariant(v);
        const QJsonValue ok = checked(s, n, json);
        if (ok.isUndefined())
            return false;
        accepted.append({s, n, ok});
    }

    // Merge into what is on disk now, so changes made by others survive.
    QJsonObject next;
    if (!readDisk(next)) {
        next = m_raw;
        if (QFileInfo(m_path).isFile()) { // broken file: keep a copy before replacing it
            QFile::remove(m_path + QStringLiteral(".bad"));
            QFile::copy(m_path, m_path + QStringLiteral(".bad"));
        }
    }
    for (const auto &c : std::as_const(accepted)) {
        QJsonObject sec = next.value(c.section).toObject();
        sec.insert(c.name, c.value);
        next.insert(c.section, sec);
    }

    bool ok = QDir().mkpath(QFileInfo(m_path).path());
    if (ok) {
        QSaveFile f(m_path);
        ok = f.open(QIODevice::WriteOnly);
        if (ok) {
            f.write(QJsonDocument(next).toJson());
            ok = f.commit();
        }
    }
    // the running session honours the change even if it cannot be stored
    m_raw = next;
    rebuild();
    emit changed();
    if (!ok)
        emit saveFailed(tr("Settings could not be saved."));
    return ok;
}
