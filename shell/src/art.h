// Procedurally painted wallpapers, hero art, icons and QR codes (one static texture each).
#pragma once
#include <QImage>
#include <QQuickImageProvider>

namespace art {
QImage wallpaper(const QString &name, const QSize &size);
QImage hero(const QColor &base, const QColor &accent, const QSize &size);
QImage icon(const QString &name, const QColor &color, int size);
QImage qrImage(const QByteArray &text, int size);
QImage blurred(const QImage &source, const QSize &size);
QImage loadScaled(const QString &path, const QSize &size);
// soft colour blobs on transparency, drawn over the backdrop for an application
QImage glow(const QColor &base, const QColor &accent, const QSize &size);
// a picture file cropped to "size" with rounded corners and an optional progress line
// (progress in permille, < 0 = none); a stand-in drawn from the path when unreadable
QImage picture(const QString &path, const QSize &size, int radius, int progress, const QColor &accent);
}

// image://polaris/{wall/<name>[/<radius>] | art/<rrggbb>/<rrggbb> | glow/<rrggbb>/<rrggbb> | icon/<name>/<aarrggbb>
//                  | pic/<radius>/<permille>/<rrggbb>/<base64url path> | qr/<base64url>}
class ArtProvider : public QQuickImageProvider {
public:
    ArtProvider() : QQuickImageProvider(QQuickImageProvider::Image) {}
    QImage requestImage(const QString &id, QSize *size, const QSize &requested) override;
};
