// Pure parsers for the output of nmcli, bluetoothctl and wpctl.
#pragma once
#include <QSet>
#include <QStringList>
#include <QVariantList>
#include <QVariantMap>

namespace parsers {
QStringList splitTerse(const QString &line);
QVariantList wifiList(const QString &terse); // fields IN-USE,SSID,SIGNAL,SECURITY
QVariantList markKnown(QVariantList networks, const QString &savedNames); // adds "known"
QVariantList btDevices(const QString &all, const QString &paired, const QString &connected);
bool btPowered(const QString &show);
bool isMac(const QString &s);
bool volume(const QString &out, double &volume, bool &muted);
QVariantList sinks(const QString &status);
// the sound cards of `pactl -f json list cards`: [{name, description, profiles: [{name, description,
// available, active}]}]; cards with a single choice are left out, the "off" profile too
QVariantList cardProfiles(const QByteArray &json);
// The HDMI profile to switch to now: {card, profile} or empty. A card whose HDMI profile is available
// but not active gets it once ("card/profile" is then kept in `applied`, so a later manual choice of the
// user stays); a profile that is not available any more is forgotten, so the next plug-in switches again.
// A profile that keeps the analog output as well is preferred.
QVariantMap hdmiProfileToApply(const QVariantList &cards, QSet<QString> &applied);
// fields TYPE,STATE of "nmcli device": "wired" | "wifi" | "offline"
QString networkKind(const QString &terse);
// first line of /proc/stat: time spent working and in total since boot
bool cpuTimes(const QString &stat, quint64 &busy, quint64 &total);
// /proc/meminfo: memoryTotal, memoryUsed, swapTotal, swapUsed in bytes
QVariantMap memory(const QString &meminfo);
}
