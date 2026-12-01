// Small host facts for the UI: fonts, phone-remote status, picture browsing, first start.
#pragma once
#include <QObject>
#include <QVariantList>

class Platform : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString displayFont READ displayFont CONSTANT)
    Q_PROPERTY(QString bodyFont READ bodyFont CONSTANT)
    Q_PROPERTY(QString version READ version CONSTANT)
    Q_PROPERTY(QString remoteUrl READ remoteUrl NOTIFY remoteChanged)
    Q_PROPERTY(QString remotePin READ remotePin NOTIFY remoteChanged)
    Q_PROPERTY(QString remoteQr READ remoteQr NOTIFY remoteChanged)
    Q_PROPERTY(bool welcomed READ welcomed NOTIFY welcomedChanged)
    Q_PROPERTY(bool greeter READ greeter CONSTANT)
public:
    Platform(const QString &runtimeDir, const QString &stateDir, bool greeter = false, QObject *parent = nullptr);
    bool greeter() const { return m_greeter; }

    QString displayFont() const { return m_displayFont; }
    QString bodyFont() const { return m_bodyFont; }
    QString version() const;
    QString remoteUrl() const { return m_url; }
    QString remotePin() const { return m_pin; }
    QString remoteQr() const; // image URL of the QR code, "" if there is none
    bool welcomed() const;

    Q_INVOKABLE void refreshRemote();
    Q_INVOKABLE void setWelcomed();
    // the on-screen keyboard for applications; running it again closes it
    Q_INVOKABLE bool keyboardAvailable() const;
    Q_INVOKABLE bool startKeyboard();
    static QString keyboardProgram();
    // folders first, then pictures; "" lists the starting places
    Q_INVOKABLE QVariantList listPictures(const QString &dir) const;
    Q_INVOKABLE QString parentDir(const QString &dir) const;
    Q_INVOKABLE QString fileUrl(const QString &path) const;
    Q_INVOKABLE bool isReadableImage(const QString &path) const;
    // image URL: the file cropped to the requested size with rounded corners;
    // progress 0..1 draws a progress line, a negative value none
    // image URL of a QR code for the text, "" if it is too long
    Q_INVOKABLE QString qrUrl(const QString &text) const;
    Q_INVOKABLE QString pictureUrl(const QString &path, int radius, double progress,
                                   const QString &accent) const;

signals:
    void remoteChanged();
    void welcomedChanged();

private:
    QStringList roots() const;
    QString m_runtimeDir, m_stateDir, m_displayFont, m_bodyFont, m_url, m_pin;
    bool m_greeter = false;
};
