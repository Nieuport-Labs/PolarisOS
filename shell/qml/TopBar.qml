// Menu button and "Home" on the left; network, clock, settings and the account on the right.
import QtQuick

Item {
    id: bar
    signal menuRequested()
    signal homeRequested()
    property alias menuButton: logo
    property alias homeButton: homePill
    readonly property var me: Accounts.me
    readonly property bool signedIn: me.name !== undefined
    height: Theme.px(44)

    function items() { return [logo, homePill, settings, signedIn ? who : power] }

    Timer { interval: 30000; repeat: true; running: bar.visible; triggeredOnStart: true; onTriggered: Sys.networkRefresh() }

    Row {
        spacing: Theme.px(10)
        Focusable {
            id: logo
            navId: "nav:menu"
            width: Theme.px(44)
            height: width
            radius: width / 2
            ring: false
            Accessible.name: qsTr("Menu")
            onActivated: bar.menuRequested()
            Rectangle { anchors.fill: parent; radius: width / 2; color: logo.activeFocus ? Theme.light : Theme.chip }
            Image {
                anchors.centerIn: parent
                width: Theme.px(26)
                height: width
                sourceSize: Qt.size(width, height)
                source: "qrc:/branding/mark.svg"
            }
        }
        Pill {
            id: homePill
            navId: "nav:home"
            text: qsTr("Home")
            pad: 22
            height: Theme.px(44)
            onActivated: bar.homeRequested()
        }
    }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(10)
        Row {
            height: Theme.px(44)
            spacing: Theme.px(14)
            rightPadding: Theme.px(6)
            Icon {
                objectName: "networkIcon"
                visible: Sys.network !== "unknown"
                name: Sys.network === "wired" ? "ethernet" : Sys.network === "wifi" ? "wifi" : "offline"
                tint: Sys.network === "offline" ? Theme.warn : Theme.dim
                size: 20
                anchors.verticalCenter: parent.verticalCenter
            }
            Label {
                height: parent.height
                text: Theme.now.toLocaleTimeString(Theme.locale, "H:mm")
                size: 17
                font.weight: Font.Medium
            }
        }
        Pill {
            id: settings
            navId: "nav:settings"
            width: Theme.px(44)
            height: width
            pad: 0
            iconSize: 22
            icon: "settings"
            Accessible.name: qsTr("Settings")
            onActivated: Ui.shell.open("settings")
        }
        Focusable { // account and power in one button
            id: who
            navId: "nav:account"
            visible: bar.signedIn
            width: content.width + Theme.px(24)
            height: Theme.px(44)
            radius: height / 2
            ring: false
            focusScale: 1.04
            Accessible.name: qsTr("Account and power")
            onActivated: Ui.shell.open("account")
            Rectangle { anchors.fill: parent; radius: who.radius; color: who.activeFocus ? Theme.light : Theme.chip }
            Row {
                id: content
                x: Theme.px(6)
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.px(10)
                Avatar { account: bar.me; size: 32; anchors.verticalCenter: parent.verticalCenter }
                Label {
                    text: bar.me.name || ""
                    width: Math.min(Math.ceil(implicitWidth), Theme.px(180))
                    size: 15
                    font.weight: Font.DemiBold
                    color: who.activeFocus ? Theme.ink : Theme.text
                    anchors.verticalCenter: parent.verticalCenter
                }
                Icon { name: "power"; tint: who.activeFocus ? Theme.ink : Theme.text; size: 20; anchors.verticalCenter: parent.verticalCenter }
            }
        }
        Pill {
            id: power
            navId: "nav:account"
            visible: !bar.signedIn
            width: Theme.px(44)
            height: width
            pad: 0
            iconSize: 22
            icon: "power"
            Accessible.name: qsTr("Power")
            onActivated: Ui.shell.open("account")
        }
    }
}
