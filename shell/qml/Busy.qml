// "Something is happening": a bar which fills up, or moves while the amount is unknown.
import QtQuick

Rectangle {
    id: bar
    property int percent: -1             // -1: unknown
    height: Theme.px(6)
    radius: height / 2
    color: Qt.rgba(1, 1, 1, 0.25)
    clip: true

    Rectangle {
        id: fill
        height: parent.height
        radius: bar.radius
        color: Theme.accent
        width: bar.percent < 0 ? parent.width * 0.3 : parent.width * Math.min(100, bar.percent) / 100
        x: 0
        SequentialAnimation on x {
            running: bar.visible && bar.percent < 0
            loops: Animation.Infinite
            NumberAnimation { from: 0; to: bar.width * 0.7; duration: 800; easing.type: Easing.InOutQuad }
            NumberAnimation { from: bar.width * 0.7; to: 0; duration: 800; easing.type: Easing.InOutQuad }
            onRunningChanged: if (!running) fill.x = 0
        }
    }
}
