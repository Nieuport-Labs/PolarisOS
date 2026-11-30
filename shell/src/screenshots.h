// Automated screenshot run: every scene at every size.
#pragma once
#include <QStringList>

class Context;
class QQuickWindow;

int takeScreenshots(Context &context, QQuickWindow *window, const QString &dir,
                    const QStringList &sizes, const QStringList &only);
