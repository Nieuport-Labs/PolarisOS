// Pure parsers for the output of nmcli, bluetoothctl and wpctl.
#pragma once
#include <QStringList>
#include <QVariantList>

namespace parsers {
QStringList splitTerse(const QString &line);
QVariantList wifiList(const QString &terse); // fields IN-USE,SSID,SIGNAL,SECURITY
QVariantList markKnown(QVariantList networks, const QString &savedNames); // adds "known"
QVariantList btDevices(const QString &all, const QString &paired, const QString &connected);
bool btPowered(const QString &show);
bool isMac(const QString &s);
bool volume(const QString &out, double &volume, bool &muted);
QVariantList sinks(const QString &status);
// fields TYPE,STATE of "nmcli device": "wired" | "wifi" | "offline"
QString networkKind(const QString &terse);
}
