// Procedurally painted wallpapers, hero art, icons and QR codes (one static texture each).
#pragma once
#include <QImage>
#include <QQuickImageProvider>

namespace art {
QImage wallpaper(const QString &name, const QSize &size);
QImage hero(const QColor &base, const QColor &accent, const QSize &size);
QImage card(const QColor &base, const QColor &accent, const QSize &size, int radius);
QImage icon(const QString &name, const QColor &color, int size);
QImage qrImage(const QByteArray &text, int size);
QImage blurred(const QImage &source, const QSize &size);
QImage loadScaled(const QString &path, const QSize &size);
}

// image://polaris/{wall/<name> | art/<rrggbb>/<rrggbb> | card/<rrggbb>/<rrggbb>/<radius> | icon/<name>/<aarrggbb> | qr/<base64url>}
class ArtProvider : public QQuickImageProvider {
public:
    ArtProvider() : QQuickImageProvider(QQuickImageProvider::Image) {}
    QImage requestImage(const QString &id, QSize *size, const QSize &requested) override;
};
