// Explanation or warning text.
import QtQuick

Rectangle {
    id: notice
    property string text
    property bool warning: false
    width: parent ? parent.width : 0
    height: label.implicitHeight + (warning ? Theme.px(22) : Theme.px(6))
    radius: Theme.px(18)
    color: warning ? Qt.rgba(1, 0.69, 0.125, 0.14) : "transparent"
    border.width: warning ? 1 : 0
    border.color: Qt.rgba(1, 0.69, 0.125, 0.55)

    Label {
        id: label
        x: notice.warning ? Theme.px(16) : Theme.px(4)
        width: parent.width - x * 2
        anchors.verticalCenter: parent.verticalCenter
        text: notice.text
        size: 13
        color: notice.warning ? "#ffd98a" : Theme.dim
        wrapMode: Text.WordWrap
    }
}
