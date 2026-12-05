// One resource: its name, a figure and how much of it is used.
import QtQuick

Rectangle {
    id: card
    property string label
    property string value
    property string note
    property real share: -1          // 0..1, below zero = not known yet
    width: parent ? parent.width : 0
    height: content.height + Theme.px(26)
    radius: Theme.px(18)
    color: Theme.card

    Column {
        id: content
        x: Theme.px(18)
        y: Theme.px(13)
        width: parent.width - Theme.px(36)
        spacing: Theme.px(7)
        Item {
            width: parent.width
            height: Theme.px(22)
            Label { text: card.label; size: 15; font.weight: Font.Medium; height: parent.height }
            Label { anchors.right: parent.right; text: card.value; size: 15; height: parent.height }
        }
        Rectangle {
            width: parent.width
            height: Theme.px(8)
            radius: height / 2
            color: Qt.rgba(1, 1, 1, 0.14)
            Rectangle {
                visible: card.share > 0
                width: Math.max(parent.height, parent.width * Math.min(1, card.share))
                height: parent.height
                radius: height / 2
                color: card.share > 0.9 ? "#e5534b" : Theme.accent
                Behavior on width { NumberAnimation { duration: Theme.motion(200) } }
            }
        }
        Label {
            visible: card.note !== ""
            width: parent.width
            text: card.note
            size: 12
            color: Theme.dim
            wrapMode: Text.WordWrap
        }
    }
}
