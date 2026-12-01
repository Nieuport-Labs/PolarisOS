// The Menu key: quick settings in a side panel.
import QtQuick

NavScope {
    id: quick
    anchors.fill: parent
    readonly property var audio: Sys.audio
    defaultItem: homeButton
    Component.onCompleted: Sys.audioRefresh()

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.45) }
    MouseArea {
        anchors.fill: parent
        onClicked: quick.closeRequested()
        onWheel: function (wheel) { wheel.accepted = true }
    }
    Rectangle {
        anchors { top: parent.top; bottom: parent.bottom; right: parent.right }
        width: Math.min(parent.width, Theme.px(420))
        color: Theme.panel
        MouseArea { anchors.fill: parent }

        TvFlick {
            id: flick
            anchors { fill: parent; bottomMargin: Theme.footer }
            contentWidth: width
            contentHeight: column.height + Theme.px(32)
            Column {
                id: column
                x: Theme.px(24)
                y: Theme.px(20)
                width: flick.width - Theme.px(48)
                spacing: Theme.px(8)
                Item {
                    width: parent.width
                    height: Theme.px(44)
                    Label { text: qsTr("Quick settings"); display: true; size: 23; font.weight: Font.DemiBold; height: parent.height }
                    Label {
                        anchors.right: parent.right
                        height: parent.height
                        text: Theme.now.toLocaleTimeString(Theme.locale, "H:mm")
                        display: true
                        size: 23
                        color: Theme.dim
                    }
                }
                Row {
                    visible: quick.audio.available
                    spacing: Theme.px(10)
                    height: Theme.px(46)
                    Pill { navId: "quick:down"; text: "−"; textSize: 18; width: Theme.px(60); onActivated: Sys.audioStep(-5) }
                    Label {
                        width: column.width - Theme.px(60 * 3 + 30)
                        height: parent.height
                        horizontalAlignment: Text.AlignHCenter
                        text: quick.audio.muted ? qsTr("Muted") : qsTr("Volume %1 %").arg(quick.audio.volume)
                        size: 16
                        font.weight: Font.Bold
                    }
                    Pill { navId: "quick:up"; text: "+"; textSize: 18; width: Theme.px(60); onActivated: Sys.audioStep(5) }
                    Pill { navId: "quick:mute"; icon: "mute"; width: Theme.px(60); selected: quick.audio.muted; onActivated: Sys.audioToggleMute() }
                }
                Notice { visible: !quick.audio.available; text: quick.audio.error }
                Pill {
                    id: homeButton
                    navId: "quick:home"; width: parent.width; alignLeft: true; radius: Theme.px(12)
                    icon: "home"; text: qsTr("Home"); onActivated: Ui.shell.goHome()
                }
                Pill {
                    navId: "quick:running"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "windows"
                    text: Ui.shell && Ui.shell.openWindows.length ? qsTr("Running (%1)").arg(Ui.shell.openWindows.length) : qsTr("Running")
                    onActivated: { Ui.shell.close(quick); Ui.shell.open("switcher") }
                }
                Pill {
                    navId: "quick:keyboard"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "keyboard"
                    text: qsTr("Keyboard"); onActivated: Ui.shell.openKeyboard()
                }
                Pill {
                    navId: "quick:layout"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "apps"
                    text: qsTr("Layout: %1").arg(Cfg.ui.layout === "panel" ? qsTr("Panel") : qsTr("Cinema"))
                    onActivated: Cfg.set("ui.layout", Cfg.ui.layout === "panel" ? "kino" : "panel")
                }
                Pill {
                    navId: "quick:picture"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "display"
                    text: qsTr("Picture and edges")
                    onActivated: { Ui.shell.close(quick); Ui.shell.open("settings", { page: "picture" }) }
                }
                Pill {
                    navId: "quick:settings"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "settings"
                    text: qsTr("Settings")
                    onActivated: { Ui.shell.close(quick); Ui.shell.open("settings") }
                }
                Item { width: 1; height: Theme.px(8) }
                Pill {
                    navId: "quick:suspend"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "sleep"
                    text: qsTr("Sleep"); onActivated: Ui.shell.powerAction("suspend")
                }
                Pill {
                    navId: "quick:reboot"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "restart"
                    text: qsTr("Restart"); onActivated: Ui.shell.powerAction("reboot")
                }
                Pill {
                    navId: "quick:poweroff"; width: parent.width; alignLeft: true; radius: Theme.px(12); icon: "power"
                    text: qsTr("Shut down"); onActivated: Ui.shell.powerAction("poweroff")
                }
            }
        }
    }
}
