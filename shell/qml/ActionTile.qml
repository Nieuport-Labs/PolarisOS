// "Add" and "Edit" at the end of the application row: tiles that act on the home screen itself.
import QtQuick

Focusable {
    id: tile
    property string text
    property string icon
    property bool selected: false
    readonly property color ink: selected ? Theme.onAccent : Theme.soft
    width: Theme.px(120 * Theme.tileScale)
    height: Theme.px(96 * Theme.tileScale)
    radius: Theme.px(20)

    Rectangle {
        anchors.fill: parent
        radius: tile.radius
        color: tile.selected ? Theme.accent : Theme.card
    }
    Column {
        anchors.centerIn: parent
        spacing: Theme.px(6)
        Icon { name: tile.icon; size: 24; tint: tile.ink; anchors.horizontalCenter: parent.horizontalCenter }
        Label {
            text: tile.text
            size: 13
            color: tile.ink
            font.weight: Font.DemiBold
            width: Math.min(implicitWidth, tile.width - Theme.px(10))
            anchors.horizontalCenter: parent.horizontalCenter
        }
    }
}
