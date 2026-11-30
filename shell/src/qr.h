// Tiny QR encoder: byte mode, versions 1-5, error correction L (enough for a LAN URL).
#pragma once
#include <QByteArray>
#include <QStringList>

namespace qr {
QByteArray reedSolomon(const QByteArray &data, int ecLength);
QStringList encode(const QByteArray &text); // rows of '0'/'1'; empty if it does not fit
}
