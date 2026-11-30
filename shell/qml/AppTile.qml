// Application tile: its icon if it has one, otherwise the name set on the brand colour.
import QtQuick

Focusable {
    id: tile
    property var app: ({})
    property bool moving: false
    readonly property bool installed: app.installed !== false
    readonly property bool running: Ui.shell ? Ui.shell.runningIds.indexOf(app.id) >= 0 : false
    holdable: true
    width: Theme.px(168 * Theme.tileScale)
    height: Theme.px(94 * Theme.tileScale)

    Rectangle {
        anchors.fill: parent
        radius: tile.radius
        color: tile.app.color || "#2a2f3b"
        border.width: 1
        border.color: Qt.rgba(1, 1, 1, 0.14)
        antialiasing: true
        Image {
            id: art
            visible: status === Image.Ready
            anchors.fill: parent
            anchors.margins: Math.round(parent.height * 0.14)
            source: tile.app.icon || ""
            sourceSize: Qt.size(width, height)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
        }
        Text {
            visible: !art.visible
            anchors.fill: parent
            anchors.margins: Theme.px(10)
            text: tile.app.name || ""
            textFormat: Text.PlainText
            color: tile.app.textColor || "#ffffff"
            font.family: Theme.displayFont
            font.weight: Font.Bold
            font.pixelSize: Theme.px(21 * Theme.tileScale)
            minimumPixelSize: Theme.px(10)
            fontSizeMode: Text.Fit
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        Rectangle { // not installed yet
            visible: !tile.installed
            anchors.fill: parent
            radius: tile.radius
            color: Qt.rgba(0, 0, 0, 0.45)
            Rectangle {
                anchors { right: parent.right; top: parent.top; margins: Theme.px(7) }
                width: Theme.px(24)
                height: width
                radius: width / 2
                color: Qt.rgba(0, 0, 0, 0.65)
                Icon { anchors.centerIn: parent; name: "plus"; size: 15 }
            }
        }
        Rectangle { // running
            visible: tile.running
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(6) }
            width: Theme.px(26)
            height: Theme.px(4)
            radius: height / 2
            color: Theme.accent
        }
        Rectangle { // being moved
            visible: tile.moving
            anchors.fill: parent
            radius: tile.radius
            color: Qt.rgba(0, 0, 0, 0.6)
            Label { anchors.centerIn: parent; text: "◀  ▶"; size: 24; color: "#ffffff" }
        }
    }
}
