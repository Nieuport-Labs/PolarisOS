// The panel behind the logo button: Home, Apps, Games, Store and the running applications.
import QtQuick

NavScope {
    id: side
    anchors.fill: parent
    defaultItem: homeItem
    readonly property int running: Ui.shell ? Ui.shell.openWindows.length : 0

    function go(name, props) {
        var shell = Ui.shell
        shell.close(side)
        shell.open(name, props)
    }
    arrowHandler: function (dir) {
        if (dir === "right") {
            closeRequested()
            return true
        }
        return dir === "left"
    }
    // the menu button reopens nothing: the focus comes back to "Home"
    Component.onCompleted: if (Ui.shell && Ui.shell.home) Ui.shell.home.lastNavId = "nav:home"

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.55) }
    MouseArea {
        anchors.fill: parent
        onClicked: side.closeRequested()
        onWheel: function (wheel) { wheel.accepted = true }
    }
    Rectangle {
        id: panel
        objectName: "sidePanel"
        y: Theme.px(14)
        width: Theme.px(292)
        height: parent.height - Theme.px(28)
        radius: Theme.px(28)
        color: Theme.panel
        x: -width
        NumberAnimation on x { to: Theme.px(14); duration: 200; easing.type: Easing.OutCubic; running: true }
        onHeightChanged: flick.settle()
        MouseArea { anchors.fill: parent }

        TvFlick {
            id: flick
            anchors { fill: parent; topMargin: Theme.px(12); bottomMargin: Theme.px(12) }
            contentWidth: width
            contentHeight: column.height + Theme.px(16)
            Column {
                id: column
                x: Theme.px(18)
                y: Theme.px(8)
                width: flick.width - Theme.px(36)
                spacing: Theme.px(4)
                Row {
                    x: Theme.px(8)
                    height: Theme.px(48)
                    spacing: Theme.px(12)
                    bottomPadding: Theme.px(10)
                    Image {
                        width: Theme.px(28)
                        height: width
                        sourceSize: Qt.size(width, height)
                        source: "qrc:/branding/mark.svg"
                    }
                    Label { text: "PolarisOS"; display: true; size: 19; font.weight: Font.DemiBold; height: Theme.px(28) }
                }
                component Entry: Pill {
                    width: parent ? parent.width : 0
                    height: Theme.px(48)
                    radius: Theme.px(16)
                    alignLeft: true
                    flat: true
                    pad: 14
                    focusScale: 1.015
                    textSize: 15.5
                    selectedFill: Theme.raised
                }
                Entry { id: homeItem; navId: "side:home"; icon: "home"; text: qsTr("Home"); selected: true; onActivated: Ui.shell.goHome() }
                Entry { navId: "side:apps"; icon: "apps"; text: qsTr("Apps"); onActivated: side.go("apps") }
                Entry { navId: "side:games"; icon: "games"; text: qsTr("Games"); onActivated: side.go("apps", { category: "games" }) }
                Entry { navId: "side:store"; icon: "store"; text: "Store"; onActivated: side.go("store") }
                Entry {
                    navId: "side:running"; icon: "windows"; text: qsTr("Running")
                    note: side.running ? String(side.running) : ""
                    onActivated: side.go("switcher")
                }
                Entry {
                    navId: "side:install"; icon: "plus"; text: qsTr("Install to disk")
                    visible: Installer.available
                    onActivated: side.go("settings", { page: "install" })
                }
            }
        }
    }
}
