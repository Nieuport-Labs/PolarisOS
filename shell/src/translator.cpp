#include "translator.h"

#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>

bool Translator::loadJson(const QString &path)
{
    QFile f(path);
    if (!f.open(QIODevice::ReadOnly))
        return false;
    const QJsonObject o = QJsonDocument::fromJson(f.readAll()).object();
    m_strings.clear();
    for (auto it = o.begin(); it != o.end(); ++it)
        m_strings.insert(it.key(), it.value().toString());
    return !m_strings.isEmpty();
}

QString Translator::translate(const char *, const char *sourceText, const char *, int) const
{
    return m_strings.value(QString::fromUtf8(sourceText)); // null = keep the source text
}
