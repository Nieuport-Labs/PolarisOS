// Source strings are English (qsTr/tr); other languages are JSON dictionaries,
// so that no Qt Linguist tools are needed at build time.
#pragma once
#include <QHash>
#include <QTranslator>

class Translator : public QTranslator {
    Q_OBJECT
public:
    using QTranslator::QTranslator;
    bool loadJson(const QString &path);
    bool isEmpty() const override { return m_strings.isEmpty(); }
    QString translate(const char *context, const char *sourceText, const char *disambiguation = nullptr,
                      int n = -1) const override;

private:
    QHash<QString, QString> m_strings;
};
