// A title that was left unfinished: picture with progress, name and time left below.
import QtQuick

Focusable {
    id: card
    property var item: ({})
    width: Theme.px(236 * Theme.tileScale)
    height: pic.height + Theme.px(25)
    radius: Theme.px(18)
    ring: false
    focusScale: 1.0

    function timeLeft() {
        return item.minutesLeft > 0 ? qsTr("%1 min left").arg(item.minutesLeft) : item.subtitle || ""
    }

    Item {
        id: pic
        width: parent.width
        height: Theme.px(98 * Theme.tileScale)
        scale: card.activeFocus ? 1.05 : 1
        Behavior on scale { NumberAnimation { duration: Theme.motion(130); easing.type: Easing.OutCubic } }
        Image {
            anchors.fill: parent
            asynchronous: true
            sourceSize: Qt.size(Math.round(width), Math.round(height))
            source: card.width > 1
                    ? Host.pictureUrl(card.item.thumbnail || card.item.backdrop || card.item.id || "", card.radius,
                                      card.item.progress || 0, String(Theme.accent)) : ""
        }
        Rectangle {
            visible: card.activeFocus
            anchors.fill: parent
            anchors.margins: -Theme.px(3)
            radius: card.radius + Theme.px(3)
            color: "transparent"
            border.width: Theme.px(3)
            border.color: Theme.ink
            antialiasing: true
        }
        Rectangle {
            visible: card.activeFocus
            anchors.fill: parent
            anchors.margins: -Theme.px(6)
            radius: card.radius + Theme.px(6)
            color: "transparent"
            border.width: Theme.px(3)
            border.color: Theme.light
            antialiasing: true
        }
    }
    Row {
        anchors { left: parent.left; bottom: parent.bottom }
        spacing: Theme.px(8)
        Label {
            id: title
            text: card.item.title || ""
            size: 13
            font.weight: Font.Medium
            width: Math.min(Math.ceil(implicitWidth), card.width - Math.min(Math.ceil(left.implicitWidth), card.width * 0.55) - Theme.px(8))
        }
        Label {
            id: left
            text: card.timeLeft()
            size: 13
            color: Theme.dim
            width: Math.max(0, Math.min(Math.ceil(implicitWidth), card.width - title.width - Theme.px(8)))
        }
    }
}
