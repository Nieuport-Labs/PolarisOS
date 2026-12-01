// Tells a real movement of the mouse from Qt's own hover events, which also arrive when
// something slides under a pointer that lies still. Only the former may move the selection.
#pragma once
#include <QMouseEvent>
#include <QObject>

class PointerWatch : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool moving READ moving NOTIFY movingChanged)

public:
    using QObject::QObject;
    bool moving() const { return m_moving; }

    bool eventFilter(QObject *watched, QEvent *event) override
    {
        if (!watched->isWindowType())
            return false;
        switch (event->type()) {
        case QEvent::MouseMove:
        case QEvent::MouseButtonPress: {
            // a compositor may repeat the position when its windows change
            const QPointF at = static_cast<QMouseEvent *>(event)->globalPosition();
            if (event->type() == QEvent::MouseButtonPress || (at - m_at).manhattanLength() >= 1) {
                m_at = at;
                set(true);
            }
            break;
        }
        case QEvent::KeyPress:
        case QEvent::Wheel:
            set(false);
            break;
        default:
            break;
        }
        return false;
    }

signals:
    void movingChanged();

private:
    void set(bool moving)
    {
        if (moving == m_moving)
            return;
        m_moving = moving;
        emit movingChanged();
    }
    bool m_moving = false;
    QPointF m_at{-1000, -1000};
};
