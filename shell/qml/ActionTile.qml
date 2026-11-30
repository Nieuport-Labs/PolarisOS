// "Add" and "Edit" at the end of the home row: tiles that act on the home screen itself.
import QtQuick

Focusable {
    id: tile
    property string text
    property string icon
    property bool selected: false
    width: Theme.px(168 * Theme.tileScale)
    height: Theme.px(94 * Theme.tileScale)

    Rectangle {
        anchors.fill: parent
        radius: tile.radius
        color: tile.selected ? Theme.accent : Theme.chip
        border.width: 1
        border.color: Qt.rgba(1, 1, 1, 0.18)
    }
    Column {
        anchors.centerIn: parent
        spacing: Theme.px(5)
        Icon {
            name: tile.icon
            size: 24
            tint: tile.selected ? Theme.onAccent : Theme.text
            anchors.horizontalCenter: parent.horizontalCenter
        }
        Label {
            text: tile.text
            size: 13
            color: tile.selected ? Theme.onAccent : Theme.text
            font.weight: Font.DemiBold
            width: Math.min(implicitWidth, tile.width - Theme.px(10))
            anchors.horizontalCenter: parent.horizontalCenter
        }
    }
}
