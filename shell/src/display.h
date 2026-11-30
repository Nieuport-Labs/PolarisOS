// Picture settings: overscan, surround and calibration (config + live compositor IPC).
#pragma once
#include <QObject>
#include <QSize>
#include <QVariantMap>

class Config;
class CompositorClient;

class PictureControl : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool calibration READ calibration NOTIFY calibrationChanged)
    Q_PROPERTY(QSize outputSize READ outputSize NOTIFY outputChanged)
public:
    PictureControl(Config *config, CompositorClient *compositor, const QString &cacheDir, QObject *parent = nullptr);

    // Largest value allowed for one side such that the inner area stays >= 640x360.
    static int clampSide(const QString &side, int value, const QVariantMap &others, const QSize &output);

    void setFallbackOutput(const QSize &s) { m_fallback = s; emit outputChanged(); }
    QSize outputSize() const;
    bool calibration() const { return m_calibration; }

    Q_INVOKABLE void adjust(const QString &side, int delta);
    Q_INVOKABLE void adjustAll(int delta);
    Q_INVOKABLE void reset();
    Q_INVOKABLE void restore(const QVariantMap &overscan);
    Q_INVOKABLE void setSurroundMode(const QString &mode);
    Q_INVOKABLE void setSurroundColor(const QString &color);
    Q_INVOKABLE void setCalibration(bool on);

signals:
    void calibrationChanged();
    void outputChanged();

private:
    void apply(const QVariantMap &overscan);
    void sendSurround();
    void refreshBlur();

    Config *m_config;
    CompositorClient *m_compositor;
    QString m_cacheDir;
    QSize m_fallback;
    bool m_calibration = false;
    bool m_updating = false;
    int m_generation = 0;
};
