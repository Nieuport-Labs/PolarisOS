#include "parsers.h"

#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QRegularExpression>
#include <QSet>
#include <QVariantMap>

#include <algorithm>

namespace parsers {

QStringList splitTerse(const QString &line)
{
    QStringList fields;
    QString current;
    for (int i = 0; i < line.size(); ++i) {
        const QChar c = line[i];
        if (c == QLatin1Char('\\') && i + 1 < line.size()) {
            current += line[++i];
        } else if (c == QLatin1Char(':')) {
            fields << current;
            current.clear();
        } else {
            current += c;
        }
    }
    fields << current;
    return fields;
}

static QVariantList toList(const QList<QVariantMap> &in)
{
    QVariantList r;
    for (const auto &m : in)
        r << m;
    return r;
}

QVariantList wifiList(const QString &terse)
{
    QList<QVariantMap> found;
    const auto lines = terse.split(QLatin1Char('\n'), Qt::SkipEmptyParts);
    for (const auto &line : lines) {
        const QStringList f = splitTerse(line);
        if (f.size() < 4 || f[1].isEmpty())
            continue;
        const QString security = f[3].trimmed();
        QVariantMap n{{"ssid", f[1]}, {"signal", f[2].toInt()},
                      {"secured", !security.isEmpty() && security != QLatin1String("--")},
                      {"active", f[0].trimmed() == QLatin1String("*")}};
        auto it = std::find_if(found.begin(), found.end(),
                               [&](const QVariantMap &m) { return m["ssid"] == n["ssid"]; });
        if (it == found.end()) {
            found << n;
        } else {
            n["active"] = n["active"].toBool() || (*it)["active"].toBool();
            // the access point in use describes the connection best
            if (!(f[0].trimmed() == QLatin1String("*")))
                n["signal"] = qMax(n["signal"].toInt(), (*it)["signal"].toInt());
            *it = n;
        }
    }
    std::stable_sort(found.begin(), found.end(), [](const QVariantMap &a, const QVariantMap &b) {
        if (a["active"].toBool() != b["active"].toBool())
            return a["active"].toBool();
        return a["signal"].toInt() > b["signal"].toInt();
    });
    return toList(found);
}

QVariantList markKnown(QVariantList networks, const QString &savedNames)
{
    QSet<QString> saved;
    const auto lines = savedNames.split(QLatin1Char('\n'), Qt::SkipEmptyParts);
    for (const auto &line : lines)
        saved << splitTerse(line).value(0);
    for (QVariant &v : networks) {
        QVariantMap m = v.toMap();
        m.insert("known", saved.contains(m.value("ssid").toString()));
        v = m;
    }
    return networks;
}

static QList<QPair<QString, QString>> deviceLines(const QString &text)
{
    static const QRegularExpression re(QStringLiteral("^Device ((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}) (.*)$"),
                                       QRegularExpression::MultilineOption);
    QList<QPair<QString, QString>> r;
    auto it = re.globalMatch(text);
    while (it.hasNext()) {
        const auto m = it.next();
        r.append({m.captured(1), m.captured(2).trimmed()});
    }
    return r;
}

QVariantList btDevices(const QString &all, const QString &paired, const QString &connected)
{
    QSet<QString> p, c;
    for (const auto &d : deviceLines(paired))
        p << d.first;
    for (const auto &d : deviceLines(connected))
        c << d.first;
    QList<QVariantMap> list;
    for (const auto &d : deviceLines(all)) {
        const QString mac = d.first, name = d.second;
        const bool unnamed = QString(name).replace(QLatin1Char('-'), QLatin1Char(':'))
                                 .compare(mac, Qt::CaseInsensitive) == 0;
        list << QVariantMap{{"mac", mac}, {"name", name}, {"named", !unnamed},
                            {"paired", p.contains(mac)}, {"connected", c.contains(mac)}};
    }
    auto rank = [](const QVariantMap &m) {
        return m["connected"].toBool() ? 0 : m["paired"].toBool() ? 1 : m["named"].toBool() ? 2 : 3;
    };
    std::stable_sort(list.begin(), list.end(),
                     [&](const QVariantMap &a, const QVariantMap &b) { return rank(a) < rank(b); });
    return toList(list);
}

bool btPowered(const QString &show)
{
    static const QRegularExpression re(QStringLiteral("Powered:\\s*yes"));
    return show.contains(re);
}

bool isMac(const QString &s)
{
    static const QRegularExpression re(QStringLiteral("^(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$"));
    return re.match(s).hasMatch();
}

bool volume(const QString &out, double &vol, bool &muted)
{
    static const QRegularExpression re(QStringLiteral("Volume:\\s*([0-9]+(?:\\.[0-9]+)?)"));
    const auto m = re.match(out);
    if (!m.hasMatch())
        return false;
    vol = m.captured(1).toDouble();
    muted = out.contains(QLatin1String("[MUTED]"));
    return true;
}

QVariantList sinks(const QString &status)
{
    QVariantList r;
    bool audio = false, inSinks = false;
    static const QRegularExpression re(QStringLiteral("(\\*)?\\s*(\\d+)\\.\\s+(.*?)\\s*(?:\\[vol:[^\\]]*\\])?\\s*$"));
    const auto lines = status.split(QLatin1Char('\n'));
    for (const auto &line : lines) {
        if (!line.isEmpty() && line[0].isLetter()) {
            audio = line.startsWith(QLatin1String("Audio"));
            inSinks = false;
            continue;
        }
        if (!audio)
            continue;
        if (line.trimmed().endsWith(QLatin1Char(':'))) {
            inSinks = line.contains(QLatin1String("Sinks:"));
            continue;
        }
        if (!inSinks)
            continue;
        const auto m = re.match(line);
        if (m.hasMatch())
            r << QVariantMap{{"id", m.captured(2).toInt()}, {"name", m.captured(3)},
                             {"isDefault", !m.captured(1).isEmpty()}};
    }
    return r;
}

QVariantList cardProfiles(const QByteArray &json)
{
    QVariantList cards;
    const auto doc = QJsonDocument::fromJson(json);
    if (!doc.isArray())
        return cards;
    for (const auto &c : doc.array()) {
        const QJsonObject card = c.toObject();
        const QString active = card.value(QLatin1String("active_profile")).toString();
        const QJsonObject profiles = card.value(QLatin1String("profiles")).toObject();
        QVariantList list;
        for (auto it = profiles.begin(); it != profiles.end(); ++it) {
            const QString name = it.key();
            const QJsonObject p = it.value().toObject();
            if (name == QLatin1String("off") || name.isEmpty())
                continue;
            // "available" is a flag in newer versions and the word "no" in older ones
            const QJsonValue a = p.value(QLatin1String("available"));
            const bool available = a.isBool() ? a.toBool() : a.toString() != QLatin1String("no");
            list << QVariantMap{{"name", name}, {"description", p.value(QLatin1String("description")).toString()},
                                {"available", available}, {"active", name == active}};
        }
        if (list.size() < 2)
            continue;
        const QJsonObject props = card.value(QLatin1String("properties")).toObject();
        QString description = props.value(QLatin1String("device.description")).toString();
        if (description.isEmpty())
            description = card.value(QLatin1String("name")).toString();
        cards << QVariantMap{{"name", card.value(QLatin1String("name")).toString()},
                             {"description", description}, {"profiles", list}};
    }
    return cards;
}

QVariantMap hdmiProfileToApply(const QVariantList &cards, QSet<QString> &applied)
{
    QVariantMap result;
    QSet<QString> present;
    for (const auto &c : cards) {
        const QVariantMap card = c.toMap();
        const QString cardName = card.value(QStringLiteral("name")).toString();
        QString best;
        bool bestKeepsAnalog = false, hdmiActive = false;
        for (const auto &p : card.value(QStringLiteral("profiles")).toList()) {
            const QVariantMap profile = p.toMap();
            const QString name = profile.value(QStringLiteral("name")).toString();
            if (!name.contains(QLatin1String("hdmi"), Qt::CaseInsensitive))
                continue;
            if (profile.value(QStringLiteral("active")).toBool())
                hdmiActive = true;
            if (!profile.value(QStringLiteral("available")).toBool())
                continue;
            present.insert(cardName + QLatin1Char('/') + name);
            const bool keepsAnalog = name.contains(QLatin1String("analog"), Qt::CaseInsensitive);
            if (best.isEmpty() || (keepsAnalog && !bestKeepsAnalog)) {
                best = name;
                bestKeepsAnalog = keepsAnalog;
            }
        }
        if (best.isEmpty() || hdmiActive || !result.isEmpty())
            continue;
        const QString key = cardName + QLatin1Char('/') + best;
        if (applied.contains(key))
            continue;
        applied.insert(key);
        result = QVariantMap{{"card", cardName}, {"profile", best}};
    }
    // forget what is not plugged in any more
    for (auto it = applied.begin(); it != applied.end();) {
        if (present.contains(*it))
            ++it;
        else
            it = applied.erase(it);
    }
    return result;
}

QString networkKind(const QString &terse)
{
    bool wifi = false;
    const auto lines = terse.split(QLatin1Char('\n'), Qt::SkipEmptyParts);
    for (const auto &line : lines) {
        const QStringList f = splitTerse(line);
        // "connected (externally)" and "connected (local only)" count as well
        if (f.size() < 2 || !f.at(1).startsWith(QLatin1String("connected")))
            continue;
        if (f.at(0) == QLatin1String("ethernet"))
            return QStringLiteral("wired");
        wifi |= f.at(0) == QLatin1String("wifi");
    }
    return wifi ? QStringLiteral("wifi") : QStringLiteral("offline");
}

bool cpuTimes(const QString &stat, quint64 &busy, quint64 &total)
{
    const QStringList f = stat.section(QLatin1Char('\n'), 0, 0).simplified().split(QLatin1Char(' '));
    if (f.size() < 5 || f.at(0) != QLatin1String("cpu"))
        return false;
    quint64 sum = 0, idle = 0;
    // user nice system idle iowait irq softirq steal; guest time is already in user
    for (int i = 1; i < f.size() && i <= 8; ++i) {
        const quint64 value = f.at(i).toULongLong();
        sum += value;
        if (i == 4 || i == 5)
            idle += value;
    }
    busy = sum - idle;
    total = sum;
    return true;
}

QVariantMap memory(const QString &meminfo)
{
    QHash<QString, qint64> kib;
    const auto lines = meminfo.split(QLatin1Char('\n'), Qt::SkipEmptyParts);
    for (const auto &line : lines)
        kib.insert(line.section(QLatin1Char(':'), 0, 0),
                   line.section(QLatin1Char(':'), 1).simplified().section(QLatin1Char(' '), 0, 0).toLongLong());
    if (!kib.contains(QStringLiteral("MemTotal")))
        return {};
    const auto bytes = [&kib](const char *name) { return kib.value(QLatin1String(name)) * 1024; };
    return {{"memoryTotal", bytes("MemTotal")},
            {"memoryUsed", bytes("MemTotal") - bytes("MemAvailable")},
            {"swapTotal", bytes("SwapTotal")},
            {"swapUsed", bytes("SwapTotal") - bytes("SwapFree")}};
}

} // namespace parsers
