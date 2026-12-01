#include "platform.h"

#include "qr.h"

#include <QDir>
#include <QFile>
#include <QFontDatabase>
#include <QImageReader>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QStandardPaths>
#include <QUrl>

static QString firstFont(const QStringList &preferred)
{
    const QStringList available = QFontDatabase::families();
    for (const auto &f : preferred)
        if (available.contains(f))
            return f;
    return QStringLiteral("sans-serif");
}

Platform::Platform(const QString &runtimeDir, const QString &stateDir, QObject *parent)
    : QObject(parent), m_runtimeDir(runtimeDir), m_stateDir(stateDir)
{
    m_displayFont = firstFont({"Outfit", "Inter", "Adwaita Sans", "Noto Sans", "DejaVu Sans"});
    m_bodyFont = firstFont({"Manrope", "Inter", "Adwaita Sans", "Noto Sans", "DejaVu Sans"});
    refreshRemote();
}

QString Platform::version() const
{
    return QStringLiteral(POLARIS_VERSION);
}

void Platform::refreshRemote()
{
    QString url, pin;
    QFile f(m_runtimeDir + QStringLiteral("/polaris-remote.json"));
    if (!m_runtimeDir.isEmpty() && f.open(QIODevice::ReadOnly)) {
        const QJsonObject o = QJsonDocument::fromJson(f.read(4096)).object();
        url = o.value("url").toString();
        pin = o.value("pin").toVariant().toString();
    }
    if (url != m_url || pin != m_pin) {
        m_url = url;
        m_pin = pin;
        emit remoteChanged();
    }
}

QString Platform::remoteQr() const
{
    if (m_url.isEmpty() || qr::encode(m_url.toUtf8()).isEmpty())
        return {};
    return QStringLiteral("image://polaris/qr/")
        + QString::fromLatin1(m_url.toUtf8().toBase64(QByteArray::Base64UrlEncoding | QByteArray::OmitTrailingEquals));
}

QString Platform::keyboardProgram()
{
    return qEnvironmentVariable("POLARIS_KEYBOARD", QStringLiteral("polaris-keyboard"));
}

bool Platform::keyboardAvailable() const
{
    return !QStandardPaths::findExecutable(keyboardProgram()).isEmpty();
}

bool Platform::startKeyboard()
{
    const QString program = QStandardPaths::findExecutable(keyboardProgram());
    return !program.isEmpty() && QProcess::startDetached(program, {});
}

bool Platform::welcomed() const
{
    return QFile::exists(m_stateDir + QStringLiteral("/shell-welcomed"));
}

void Platform::setWelcomed()
{
    QDir().mkpath(m_stateDir);
    QFile f(m_stateDir + QStringLiteral("/shell-welcomed"));
    if (f.open(QIODevice::WriteOnly))
        f.close();
    emit welcomedChanged();
}

QStringList Platform::roots() const
{
    QStringList r;
    const QString home = QDir::homePath();
    const QStringList candidates{home + "/Pictures", home + "/Obrázky", home, "/run/media", "/mnt",
                                 "/usr/share/backgrounds"};
    for (const auto &c : candidates)
        if (QDir(c).exists())
            r << c;
    return r;
}

QVariantList Platform::listPictures(const QString &dir) const
{
    QVariantList r;
    auto add = [&r](const QString &name, const QString &path, bool isDir) {
        r << QVariantMap{{"name", name}, {"path", path}, {"dir", isDir}};
    };
    if (dir.isEmpty()) {
        const auto places = roots();
        for (const auto &p : places)
            add(p, p, true);
        return r;
    }
    const QDir d(dir);
    const auto dirs = d.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot, QDir::Name | QDir::IgnoreCase);
    for (const auto &i : dirs)
        add(i.fileName(), i.absoluteFilePath(), true);
    const auto files = d.entryInfoList({"*.png", "*.jpg", "*.jpeg", "*.webp", "*.bmp"},
                                       QDir::Files | QDir::Readable, QDir::Name | QDir::IgnoreCase);
    for (const auto &i : files)
        add(i.fileName(), i.absoluteFilePath(), false);
    return r.mid(0, 200); // one screenful of scrolling is plenty on a TV
}

QString Platform::parentDir(const QString &dir) const
{
    if (dir.isEmpty() || roots().contains(dir))
        return {};
    QDir d(dir);
    return d.cdUp() ? d.absolutePath() : QString();
}

QString Platform::fileUrl(const QString &path) const
{
    return path.isEmpty() ? QString() : QUrl::fromLocalFile(path).toString();
}

bool Platform::isReadableImage(const QString &path) const
{
    return !path.isEmpty() && QImageReader(path).canRead();
}
