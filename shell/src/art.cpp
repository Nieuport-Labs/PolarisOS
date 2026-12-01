#include "art.h"

#include "qr.h"

#include <QImageReader>
#include <QPainter>
#include <QPainterPath>
#include <QRandomGenerator>
#include <QSvgRenderer>

#include <cmath>
#include <numbers>

namespace art {

// elliptical radial glow
static void glow(QPainter &p, const QRectF &area, QPointF centre, qreal rx, qreal ry, QColor color)
{
    p.save();
    p.translate(centre);
    p.scale(rx, ry);
    QRadialGradient g(QPointF(0, 0), 1.0);
    g.setColorAt(0, color);
    QColor mid = color;
    mid.setAlphaF(color.alphaF() * 0.45f);
    g.setColorAt(0.5, mid);
    color.setAlpha(0);
    g.setColorAt(1.0, color);
    const QRectF local((area.left() - centre.x()) / rx, (area.top() - centre.y()) / ry,
                       area.width() / rx, area.height() / ry);
    p.fillRect(local, g);
    p.restore();
}

// Breaks up the banding that wide dark gradients show on a TV panel.
static void dither(QImage &img)
{
    QRandomGenerator rng(7);
    for (int y = 0; y < img.height(); ++y) {
        auto *line = reinterpret_cast<QRgb *>(img.scanLine(y));
        for (int x = 0; x < img.width(); ++x) {
            const int n = int(rng.generate() % 3) - 1;
            const QRgb c = line[x];
            line[x] = qRgb(qBound(0, qRed(c) + n, 255), qBound(0, qGreen(c) + n, 255), qBound(0, qBlue(c) + n, 255));
        }
    }
}

static QImage canvas(const QSize &size)
{
    return QImage(size.isEmpty() ? QSize(1280, 720) : size, QImage::Format_RGB32);
}

// Official branding wallpapers (vector), rendered once at the size that is shown.
// The build strips their baked-in credit: the shell draws it itself, so that it is
// never hidden behind content and never appears twice.
QImage wallpaper(const QString &name, const QSize &size)
{
    static const QStringList known{"midnight", "lagoon", "graphite"};
    const QString id = known.contains(name) ? name : known.first();
    QImage img = canvas(size);
    img.fill(QColor("#0a0d16"));
    QSvgRenderer svg(QStringLiteral(":/branding/wallpaper-%1.svg").arg(id));
    if (svg.isValid()) {
        const QSizeF scaled = QSizeF(svg.defaultSize()).scaled(img.size(), Qt::KeepAspectRatioByExpanding);
        QPainter p(&img);
        p.setRenderHint(QPainter::Antialiasing);
        svg.render(&p, QRectF(QPointF((img.width() - scaled.width()) / 2, (img.height() - scaled.height()) / 2), scaled));
        p.end();
        dither(img);
    }
    return img;
}

// radial blobs only: cheap to paint and it scales up without visible detail loss
QImage glow(const QColor &base, const QColor &accent, const QSize &size)
{
    const QSize s = size.isEmpty() ? QSize(640, 360) : size;
    QImage img(s, QImage::Format_ARGB32_Premultiplied);
    img.fill(Qt::transparent);
    QColor key = base.hsvSaturationF() > 0.25f && base.valueF() > 0.18f ? base : accent;
    if (key.hsvSaturationF() <= 0.25f)
        key = QColor("#4f6fb5");
    const int hue = qMax(0, key.hsvHue());
    const qreal w = s.width(), h = s.height();
    const QRectF all(0, 0, w, h);
    QPainter p(&img);
    glow(p, all, QPointF(w * 0.92, h * 0.42), w * 0.42, h * 0.75, QColor::fromHsv(hue, 175, 150, 150));
    glow(p, all, QPointF(w * 0.62, h * 0.12), w * 0.34, h * 0.55, QColor::fromHsv((hue + 335) % 360, 140, 120, 105));
    glow(p, all, QPointF(w * 0.74, h * 0.78), w * 0.30, h * 0.50, QColor::fromHsv((hue + 30) % 360, 150, 110, 90));
    return img;
}

QImage picture(const QString &path, const QSize &size, int radius, int progress, const QColor &accent)
{
    const QSize s = size.isEmpty() ? QSize(472, 196) : size;
    QImage source = path.startsWith(QLatin1Char('/')) ? loadScaled(path, s) : QImage();
    if (source.isNull()) {
        // a muted film-like stand-in, always the same for the same title
        const uint hash = uint(qHash(path, 17u));
        const int hue = int(hash % 360);
        source = QImage(s, QImage::Format_RGB32);
        source.fill(QColor::fromHsv(hue, 70, 34));
        QPainter p(&source);
        const QRectF all(source.rect());
        glow(p, all, QPointF(s.width() * (0.45 + (hash % 50) / 100.0), s.height() * 0.3),
             s.width() * 0.45, s.height() * 0.9, QColor::fromHsv(hue, 120, 140, 130));
        glow(p, all, QPointF(s.width() * 0.2, s.height() * 0.95), s.width() * 0.4, s.height() * 0.8,
             QColor::fromHsv((hue + 150) % 360, 90, 110, 90));
    }
    QImage content(s, QImage::Format_ARGB32_Premultiplied);
    content.fill(Qt::transparent);
    {
        QPainter p(&content);
        p.setRenderHint(QPainter::SmoothPixmapTransform);
        p.drawImage(QPointF((s.width() - source.width()) / 2.0, (s.height() - source.height()) / 2.0), source);
        if (progress >= 0) {
            const qreal bar = qMax(2.0, s.height() / 33.0);
            p.fillRect(QRectF(0, s.height() - bar, s.width(), bar), QColor(255, 255, 255, 50));
            p.fillRect(QRectF(0, s.height() - bar, s.width() * qBound(0, progress, 1000) / 1000.0, bar), accent);
        }
    }
    // a textured brush gives antialiased rounded corners
    QImage img(s, QImage::Format_ARGB32_Premultiplied);
    img.fill(Qt::transparent);
    QPainter p(&img);
    p.setRenderHint(QPainter::Antialiasing);
    p.setPen(Qt::NoPen);
    p.setBrush(QBrush(content));
    p.drawRoundedRect(QRectF(img.rect()), radius, radius);
    return img;
}

// Abstract "night horizon" tinted by the application colour. No third-party artwork.
QImage hero(const QColor &base, const QColor &accent, const QSize &size)
{
    QImage img = canvas(size);
    const qreal w = img.width(), h = img.height();
    const QRectF all(0, 0, w, h);
    // near-black or near-white brand colours carry no hue: use the text colour instead
    QColor key = base.hsvSaturationF() > 0.25f && base.valueF() > 0.18f ? base : accent;
    if (key.hsvSaturationF() <= 0.25f)
        key = QColor("#4f6fb5");
    const int hue = qMax(0, key.hsvHue());

    QPainter p(&img);
    p.setRenderHint(QPainter::Antialiasing);
    QLinearGradient sky(0, 0, 0, h);
    sky.setColorAt(0, QColor::fromHsv(hue, 190, 38));
    sky.setColorAt(1, QColor::fromHsv((hue + 30) % 360, 185, 125));
    p.fillRect(all, sky);
    const QPointF sun(w * 0.73, h * 0.33);
    const qreal r = h * 0.14;
    glow(p, all, sun, r * 3.8, r * 3.8, QColor::fromHsv((hue + 40) % 360, 110, 255, 150));
    p.setPen(Qt::NoPen);
    p.setBrush(QColor::fromHsv((hue + 40) % 360, 60, 250));
    p.drawEllipse(sun, r, r);
    QRandomGenerator rng(quint32(hue) * 2654435761u + 11);
    for (int layer = 0; layer < 4; ++layer) {
        const qreal y = h * (0.54 + layer * 0.11);
        QPainterPath path(QPointF(0, h));
        path.lineTo(0, y);
        qreal px = 0, py = y;
        for (int i = 1; i <= 7; ++i) {
            const qreal nx = w * i / 7.0;
            const qreal ny = y - rng.generateDouble() * h * (0.19 - layer * 0.032);
            path.cubicTo(px + (nx - px) * 0.5, py, px + (nx - px) * 0.5, ny, nx, ny);
            px = nx;
            py = ny;
        }
        path.lineTo(w, h);
        path.closeSubpath();
        p.setBrush(QColor::fromHsv(hue, 175, 80 - layer * 19));
        p.drawPath(path);
    }
    p.end();
    dither(img);
    return img;
}

QImage icon(const QString &name, const QColor &color, int size)
{
    const int s = qBound(8, size, 512);
    QImage img(s, s, QImage::Format_ARGB32_Premultiplied);
    img.fill(Qt::transparent);
    QPainter p(&img);
    p.setRenderHint(QPainter::Antialiasing);
    p.scale(s / 24.0, s / 24.0);
    p.setPen(QPen(color, 1.9, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
    p.setBrush(Qt::NoBrush);
    auto line = [&p](qreal x1, qreal y1, qreal x2, qreal y2) { p.drawLine(QPointF(x1, y1), QPointF(x2, y2)); };
    auto box = [&p](qreal x, qreal y, qreal w, qreal h, qreal r = 2) { p.drawRoundedRect(QRectF(x, y, w, h), r, r); };
    auto dot = [&p, &color](qreal x, qreal y, qreal r = 1.3) {
        p.save();
        p.setPen(Qt::NoPen);
        p.setBrush(color);
        p.drawEllipse(QPointF(x, y), r, r);
        p.restore();
    };
    auto poly = [&p](std::initializer_list<QPointF> pts, bool closed = false) {
        const QList<QPointF> l(pts);
        if (closed)
            p.drawPolygon(l.constData(), int(l.size()));
        else
            p.drawPolyline(l.constData(), int(l.size()));
    };

    if (name == "home") {
        poly({{3, 11}, {12, 3.5}, {21, 11}});
        poly({{5.5, 10}, {5.5, 20}, {18.5, 20}, {18.5, 10}});
    } else if (name == "apps") {
        for (qreal x : {3.5, 13.5})
            for (qreal y : {3.5, 13.5})
                box(x, y, 7, 7);
    } else if (name == "games") {
        box(2.5, 7, 19, 11, 5.5);
        line(6.5, 12.5, 10.5, 12.5);
        line(8.5, 10.5, 8.5, 14.5);
        dot(15, 11);
        dot(17.8, 13.8);
    } else if (name == "music") {
        poly({{9, 17.5}, {9, 5}, {19, 3.5}, {19, 15.5}});
        p.drawEllipse(QPointF(6.5, 17.5), 2.6, 2.4);
        p.drawEllipse(QPointF(16.5, 15.8), 2.6, 2.4);
    } else if (name == "store") {
        poly({{4.5, 8}, {19.5, 8}, {18.5, 20.5}, {5.5, 20.5}}, true);
        p.drawArc(QRectF(8, 3, 8, 10), 0, 180 * 16);
    } else if (name == "windows") {
        box(3, 7.5, 14, 12);
        poly({{7, 4.5}, {21, 4.5}, {21, 15.5}});
    } else if (name == "settings") { // a cog wheel, as in the design
        p.setPen(QPen(color, 1.7, Qt::SolidLine, Qt::RoundCap, Qt::RoundJoin));
        poly({{10.2, 2.8}, {13.8, 2.8}, {14.3, 5.4}, {16.0, 6.4}, {18.5, 5.5}, {20.3, 8.6}, {18.3, 10.3},
              {18.3, 12.3}, {20.3, 14.0}, {18.5, 17.1}, {16.0, 16.2}, {14.3, 17.2}, {13.8, 19.8},
              {10.2, 19.8}, {9.7, 17.2}, {8.0, 16.2}, {5.5, 17.1}, {3.7, 14.0}, {5.7, 12.3}, {5.7, 10.3},
              {3.7, 8.6}, {5.5, 5.5}, {8.0, 6.4}, {9.7, 5.4}}, true);
        p.drawEllipse(QPointF(12, 11.3), 3.1, 3.1);
    } else if (name == "user") {
        p.drawEllipse(QPointF(12, 8), 4, 4);
        QPainterPath body(QPointF(4, 21));
        body.cubicTo(5, 16.5, 8, 14.5, 12, 14.5);
        body.cubicTo(16, 14.5, 19, 16.5, 20, 21);
        p.drawPath(body);
    } else if (name == "swap") {
        poly({{5, 7.5}, {19, 7.5}});
        poly({{15.5, 4}, {19, 7.5}, {15.5, 11}});
        poly({{19, 16.5}, {5, 16.5}});
        poly({{8.5, 13}, {5, 16.5}, {8.5, 20}});
    } else if (name == "logout") {
        poly({{10, 4}, {5, 4}, {5, 20}, {10, 20}});
        poly({{15, 8}, {19, 12}, {15, 16}});
        line(19, 12, 9, 12);
    } else if (name == "ethernet") {
        box(4, 4, 16, 11);
        poly({{8, 15}, {8, 19.5}, {16, 19.5}, {16, 15}});
        for (qreal x : {8.5, 12.0, 15.5})
            line(x, 7.5, x, 10.5);
    } else if (name == "offline") {
        for (qreal r : {10.0, 6.0})
            p.drawArc(QRectF(12 - r * 1.15, 18 - r * 1.15, r * 2.3, r * 2.3), 45 * 16, 90 * 16);
        dot(12, 18, 1.8);
        line(4, 3.5, 20, 20.5);
    } else if (name == "chevron-left") {
        poly({{15, 5}, {8, 12}, {15, 19}});
    } else if (name == "play") {
        p.setBrush(color);
        poly({{8, 5}, {19, 12}, {8, 19}}, true);
    } else if (name == "server") {
        box(3.5, 4, 17, 7);
        box(3.5, 13, 17, 7);
        dot(7.5, 7.5);
        dot(7.5, 16.5);
    } else if (name == "power") {
        p.drawArc(QRectF(4, 4.5, 16, 16), 125 * 16, 290 * 16);
        line(12, 2.8, 12, 11);
    } else if (name == "sleep") {
        QPainterPath a, b;
        a.addEllipse(QPointF(11.5, 12), 8.5, 8.5);
        b.addEllipse(QPointF(16.5, 8.5), 7.5, 7.5);
        p.drawPath(a.subtracted(b));
    } else if (name == "restart") {
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 60 * 16, 300 * 16);
        poly({{15.5, 2.8}, {16.2, 6.2}, {12.8, 7.2}});
    } else if (name == "plus") {
        line(12, 5, 12, 19);
        line(5, 12, 19, 12);
    } else if (name == "display") {
        box(2.5, 4.5, 19, 12.5);
        line(8, 20.5, 16, 20.5);
        line(12, 17, 12, 20.5);
    } else if (name == "wifi") {
        for (qreal r : {10.0, 6.0})
            p.drawArc(QRectF(12 - r * 1.15, 18 - r * 1.15, r * 2.3, r * 2.3), 45 * 16, 90 * 16);
        dot(12, 18, 1.8);
    } else if (name == "bluetooth") {
        poly({{6.5, 7.5}, {17, 16.5}, {12, 21}, {12, 3}, {17, 7.5}, {6.5, 16.5}});
    } else if (name == "volume" || name == "mute") {
        poly({{3.5, 9}, {7, 9}, {12, 4.5}, {12, 19.5}, {7, 15}, {3.5, 15}}, true);
        if (name == "volume") {
            p.drawArc(QRectF(10.5, 8, 8, 8), -55 * 16, 110 * 16);
            p.drawArc(QRectF(9, 4.5, 13, 15), -55 * 16, 110 * 16);
        } else {
            line(15.5, 9.5, 20.5, 14.5);
            line(20.5, 9.5, 15.5, 14.5);
        }
    } else if (name == "shield") {
        QPainterPath s2(QPointF(12, 3));
        s2.lineTo(19.5, 6);
        s2.cubicTo(19.5, 14, 17, 18.5, 12, 21);
        s2.cubicTo(7, 18.5, 4.5, 14, 4.5, 6);
        s2.closeSubpath();
        p.drawPath(s2);
        poly({{8.8, 12}, {11.2, 14.4}, {15.4, 9.6}});
    } else if (name == "phone") {
        box(6.5, 2.5, 11, 19, 2.5);
        line(10.5, 18, 13.5, 18);
    } else if (name == "flask") {
        poly({{9.5, 3.5}, {9.5, 9}, {4.5, 18.5}, {6, 20.5}, {18, 20.5}, {19.5, 18.5}, {14.5, 9}, {14.5, 3.5}});
        line(8, 3.5, 16, 3.5);
        line(7.5, 14.5, 16.5, 14.5);
    } else if (name == "palette") {
        p.drawEllipse(QPointF(12, 12), 9, 9);
        dot(8, 9.5, 1.5);
        dot(13, 7.5, 1.5);
        dot(16.5, 11.5, 1.5);
        dot(9, 15, 1.5);
    } else if (name == "globe") {
        p.drawEllipse(QPointF(12, 12), 9, 9);
        p.drawEllipse(QPointF(12, 12), 4.2, 9);
        line(3, 12, 21, 12);
    } else if (name == "info") {
        p.drawEllipse(QPointF(12, 12), 9, 9);
        line(12, 11, 12, 16.5);
        dot(12, 7.8, 1.4);
    } else if (name == "lock") {
        box(5.5, 10.5, 13, 10);
        p.drawArc(QRectF(8, 4, 8, 11), 0, 180 * 16);
    } else if (name == "check") {
        poly({{4.5, 12.5}, {9.5, 17.5}, {19.5, 6.5}});
    } else if (name == "star") {
        QPainterPath star;
        for (int i = 0; i < 10; ++i) {
            const qreal a = -std::numbers::pi / 2 + i * std::numbers::pi / 5, r = i % 2 ? 4.2 : 9.5;
            const QPointF q(12 + r * std::cos(a), 12.6 + r * std::sin(a));
            if (i)
                star.lineTo(q);
            else
                star.moveTo(q);
        }
        star.closeSubpath();
        p.setBrush(color);
        p.drawPath(star);
    } else if (name == "backspace") {
        poly({{8, 5.5}, {21, 5.5}, {21, 18.5}, {8, 18.5}, {2.5, 12}}, true);
        line(11.5, 9.5, 16.5, 14.5);
        line(16.5, 9.5, 11.5, 14.5);
    } else if (name == "keyboard") {
        box(2.5, 6, 19, 12, 3);
        for (qreal x : {6.5, 10.0, 14.0, 17.5})
            dot(x, 10, 1.0);
        line(8, 14, 16, 14);
    } else if (name == "close") {
        line(6, 6, 18, 18);
        line(18, 6, 6, 18);
    } else if (name == "enter") {
        poly({{19.5, 5.5}, {19.5, 13}, {5, 13}});
        poly({{9.5, 8.5}, {5, 13}, {9.5, 17.5}});
    } else if (name == "left") {
        line(5, 12, 19, 12);
        poly({{10.5, 6.5}, {5, 12}, {10.5, 17.5}});
    } else if (name == "right") {
        line(5, 12, 19, 12);
        poly({{13.5, 6.5}, {19, 12}, {13.5, 17.5}});
    } else if (name == "up") {
        line(12, 5, 12, 19);
        poly({{6.5, 10.5}, {12, 5}, {17.5, 10.5}});
    } else if (name == "down") {
        line(12, 5, 12, 19);
        poly({{6.5, 13.5}, {12, 19}, {17.5, 13.5}});
    } else if (name == "shift") {
        poly({{12, 3.5}, {20, 12}, {15.5, 12}, {15.5, 20}, {8.5, 20}, {8.5, 12}, {4, 12}}, true);
    } else {
        p.drawEllipse(QPointF(12, 12), 8, 8);
    }
    return img;
}

QImage qrImage(const QByteArray &text, int size)
{
    const QStringList m = qr::encode(text);
    if (m.isEmpty())
        return {};
    const int modules = m.size() + 8; // quiet zone
    const int cell = qMax(1, size / modules);
    QImage img(modules * cell, modules * cell, QImage::Format_RGB32);
    img.fill(Qt::white);
    QPainter p(&img);
    for (int y = 0; y < m.size(); ++y)
        for (int x = 0; x < m.size(); ++x)
            if (m[y][x] == QLatin1Char('1'))
                p.fillRect((x + 4) * cell, (y + 4) * cell, cell, cell, Qt::black);
    return img;
}

QImage blurred(const QImage &source, const QSize &size)
{
    // repeated smooth scaling is a cheap, good looking blur
    const QSize tiny(48, qMax(8, 48 * size.height() / qMax(1, size.width())));
    QImage img = source.scaled(tiny * 4, Qt::IgnoreAspectRatio, Qt::SmoothTransformation)
                     .scaled(tiny, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
    for (const int factor : {2, 4, 8})
        img = img.scaled(tiny * factor, Qt::IgnoreAspectRatio, Qt::SmoothTransformation);
    img = img.scaled(size, Qt::IgnoreAspectRatio, Qt::SmoothTransformation).convertToFormat(QImage::Format_RGB32);
    QPainter p(&img);
    p.fillRect(img.rect(), QColor(0, 0, 0, 90));
    p.end();
    dither(img);
    return img;
}

QImage loadScaled(const QString &path, const QSize &size)
{
    QImageReader reader(path);
    reader.setAutoTransform(true);
    const QSize s = reader.size();
    if (s.isValid() && s.width() > size.width() && s.height() > size.height())
        reader.setScaledSize(s.scaled(size, Qt::KeepAspectRatioByExpanding));
    return reader.read();
}

} // namespace art

QImage ArtProvider::requestImage(const QString &id, QSize *size, const QSize &requested)
{
    const QStringList parts = id.split(QLatin1Char('/'));
    const QString kind = parts.value(0);
    const QSize bounded = requested.width() > 0 && requested.height() > 0
        ? requested.boundedTo(QSize(1920, 1080)) : QSize(1280, 720);
    const int square = requested.width() > 0 ? requested.width() : 64;
    QImage img;
    if (kind == QLatin1String("wall")) {
        img = art::wallpaper(parts.value(1), bounded);
        const int radius = parts.value(2).toInt(); // thumbnails have rounded corners
        if (radius > 0) {
            QImage rounded(img.size(), QImage::Format_ARGB32_Premultiplied);
            rounded.fill(Qt::transparent);
            QPainter p(&rounded);
            p.setRenderHint(QPainter::Antialiasing);
            p.setPen(Qt::NoPen);
            p.setBrush(QBrush(img));
            p.drawRoundedRect(QRectF(img.rect()), radius, radius);
            p.end();
            img = rounded;
        }
    }
    else if (kind == QLatin1String("art"))
        img = art::hero(QColor(QLatin1Char('#') + parts.value(1)), QColor(QLatin1Char('#') + parts.value(2)), bounded);
    else if (kind == QLatin1String("glow"))
        img = art::glow(QColor(QLatin1Char('#') + parts.value(1)), QColor(QLatin1Char('#') + parts.value(2)),
                        bounded.boundedTo(QSize(960, 540)));
    else if (kind == QLatin1String("pic"))
        img = art::picture(QString::fromUtf8(QByteArray::fromBase64(parts.value(4).toLatin1(),
                                                                    QByteArray::Base64UrlEncoding)),
                           bounded, parts.value(1).toInt(), parts.value(2).toInt(),
                           QColor(QLatin1Char('#') + parts.value(3)));
    else if (kind == QLatin1String("icon"))
        img = art::icon(parts.value(1), QColor(QLatin1Char('#') + parts.value(2)), square);
    else if (kind == QLatin1String("qr"))
        img = art::qrImage(QByteArray::fromBase64(parts.value(1).toLatin1(), QByteArray::Base64UrlEncoding),
                           requested.width() > 0 ? requested.width() : 300);
    if (img.isNull()) {
        img = QImage(1, 1, QImage::Format_ARGB32_Premultiplied);
        img.fill(Qt::transparent);
    }
    if (size)
        *size = img.size();
    return img;
}
