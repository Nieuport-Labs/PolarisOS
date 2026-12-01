// Application tile. A package with a wide logo ("tile": "light") gets a white tile;
// one with a square icon shows it on its colour; without an icon the name is set in text.
import QtQuick

Focusable {
    id: tile
    property var app: ({})
    property bool moving: false
    readonly property bool installed: app.installed !== false
    readonly property bool running: Ui.shell && Ui.shell.runningIds ? Ui.shell.runningIds.indexOf(app.id) >= 0 : false
    readonly property bool lightTile: app.tile === "light" && art.status === Image.Ready
    readonly property bool installing: Catalog.busy.indexOf(app.id) >= 0
    readonly property bool working: installing || (Ui.shell !== null && Ui.shell !== undefined && Ui.shell.startingId === app.id)
    readonly property int percent: Catalog.progress[app.id] === undefined ? -1 : Catalog.progress[app.id]
    holdable: true
    width: Theme.px(176 * Theme.tileScale)
    height: Theme.px(96 * Theme.tileScale)
    radius: Theme.px(20)

    Rectangle {
        anchors.fill: parent
        radius: tile.radius
        color: tile.lightTile ? "#ffffff" : tile.app.color || "#2a2f3b"
        border.width: tile.lightTile ? 0 : 1
        border.color: Qt.rgba(1, 1, 1, 0.14)
        antialiasing: true
        Image {
            id: art
            visible: status === Image.Ready
            anchors.centerIn: parent
            // logo: at most 128 x 48 on a 176 x 96 tile
            width: Math.round(parent.width * (tile.app.tile === "light" ? 0.73 : 0.84))
            height: Math.round(parent.height * (tile.app.tile === "light" ? 0.50 : 0.72))
            source: tile.app.icon || ""
            sourceSize: Qt.size(width, height)
            fillMode: Image.PreserveAspectFit
            asynchronous: true
        }
        Text {
            visible: !art.visible
            anchors.fill: parent
            anchors.margins: Theme.px(12)
            text: tile.app.name || ""
            textFormat: Text.PlainText
            color: tile.app.textColor || "#ffffff"
            font.family: Theme.displayFont
            font.weight: Font.DemiBold
            font.pixelSize: Theme.px(19 * Theme.tileScale)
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
                anchors { right: parent.right; top: parent.top; margins: Theme.px(8) }
                width: Theme.px(24)
                height: width
                radius: width / 2
                color: Qt.rgba(0, 0, 0, 0.7)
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
        Rectangle { // being installed or started
            visible: tile.working
            anchors.fill: parent
            radius: tile.radius
            color: Qt.rgba(0, 0, 0, 0.6)
            Label {
                visible: tile.percent >= 0
                anchors.centerIn: parent
                text: tile.percent + " %"
                size: 20
                font.weight: Font.Bold
                color: "#ffffff"
            }
            Busy {
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(14) }
                percent: tile.percent
            }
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
