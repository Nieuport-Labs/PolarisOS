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
        width: Theme.px(272)
        height: parent.height - Theme.px(28)
        radius: Theme.px(30)
        color: Theme.panel
        border.width: 1
        border.color: Theme.line
        x: -width
        NumberAnimation on x { to: Theme.px(14); duration: Theme.motion(200); easing.type: Easing.OutCubic; running: true }
        onHeightChanged: flick.settle()
        MouseArea { anchors.fill: parent }

        TvFlick {
            id: flick
            anchors { fill: parent; topMargin: Theme.px(12); bottomMargin: Theme.px(12) }
            contentWidth: width
            contentHeight: column.height + Theme.px(16)
            Column {
                id: column
                x: Theme.px(14)
                y: Theme.px(6)
                width: flick.width - Theme.px(28)
                spacing: Theme.px(6)
                // the same round mark as in the top bar, then the name
                Row {
                    x: Theme.px(4)
                    height: Theme.px(44)
                    spacing: Theme.px(12)
                    bottomPadding: Theme.px(0)
                    Rectangle {
                        width: Theme.px(44)
                        height: width
                        radius: width / 2
                        color: Theme.chip
                        Image {
                            anchors.centerIn: parent
                            width: Theme.px(24)
                            height: width
                            sourceSize: Qt.size(width, height)
                            source: "qrc:/branding/mark.svg"
                        }
                    }
                    Label { text: "PolarisOS"; display: true; size: 18; font.weight: Font.DemiBold; height: Theme.px(44); verticalAlignment: Text.AlignVCenter }
                }
                Item { width: 1; height: Theme.px(6) }
                // pills like the buttons of the top bar
                component Entry: Pill {
                    width: parent ? parent.width : 0
                    height: Theme.px(46)
                    radius: height / 2
                    alignLeft: true
                    flat: true
                    pad: 16
                    focusScale: 1.02
                    textSize: 15
                    selectedFill: Theme.chip
                }
                component Divider: Rectangle {
                    x: Theme.px(10)
                    width: parent.width - Theme.px(20)
                    height: 1
                    color: Theme.line
                }
                Entry { id: homeItem; navId: "side:home"; icon: "home"; text: qsTr("Home"); selected: true; onActivated: Ui.shell.goHome() }
                Entry { navId: "side:apps"; icon: "apps"; text: qsTr("Apps"); onActivated: side.go("apps") }
                Entry { navId: "side:games"; icon: "games"; text: qsTr("Games"); onActivated: side.go("apps", { category: "games" }) }
                Entry { navId: "side:store"; icon: "store"; text: "Store"; onActivated: side.go("store") }
                Divider {}
                Entry {
                    navId: "side:running"; icon: "windows"; text: qsTr("Running")
                    note: side.running ? String(side.running) : ""
                    onActivated: side.go("switcher")
                }
                Entry {
                    navId: "side:settings"; icon: "settings"; text: qsTr("Settings")
                    onActivated: side.go("settings")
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
