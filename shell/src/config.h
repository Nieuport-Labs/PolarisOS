// polaris config.json: defaults, validation, atomic writes, unknown keys preserved.
#pragma once
#include <QJsonObject>
#include <QObject>
#include <QVariantMap>

class Config : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString path READ path CONSTANT)
    Q_PROPERTY(QVariantMap overscan READ overscan NOTIFY changed)
    Q_PROPERTY(QVariantMap surround READ surround NOTIFY changed)
    Q_PROPERTY(QVariantMap ui READ ui NOTIFY changed)
    Q_PROPERTY(QVariantMap browser READ browser NOTIFY changed)
    Q_PROPERTY(QVariantMap remote READ remote NOTIFY changed)
    Q_PROPERTY(QVariantMap experimental READ experimental NOTIFY changed)
public:
    explicit Config(const QString &path = defaultPath(), QObject *parent = nullptr);
    static QString defaultPath();

    void load();
    QString path() const { return m_path; }
    QVariantMap overscan() const { return section("overscan"); }
    QVariantMap surround() const { return section("surround"); }
    QVariantMap ui() const { return section("ui"); }
    QVariantMap browser() const { return section("browser"); }
    QVariantMap remote() const { return section("remote"); }
    QVariantMap experimental() const { return section("experimental"); }

    // key is "section.name"; returns the effective (validated) value
    Q_INVOKABLE QVariant value(const QString &key) const;
    Q_INVOKABLE bool set(const QString &key, const QVariant &value);
    bool setMany(const QVariantMap &values);
    // used while the user's file does not set the key itself
    void setFallback(const QString &key, const QVariant &value);

signals:
    void changed();
    void saveFailed(const QString &message);

private:
    QVariantMap section(const QString &name) const { return m_effective.value(name).toMap(); }
    bool readDisk(QJsonObject &out) const;
    void rebuild();

    QString m_path;
    QJsonObject m_raw;
    QVariantMap m_effective;
    QVariantMap m_fallbacks;
};
