// The one account and power button: who is signed in, then what can be done.
import QtQuick

NavScope {
    id: menu
    anchors.fill: parent
    readonly property var me: Accounts.me
    readonly property bool signedIn: me.name !== undefined
    defaultItem: signedIn ? switchItem : keyboardItem

    function role() {
        return me.admin ? qsTr("Administrator") : me.child ? qsTr("Child account") : qsTr("User")
    }
    function run(action) {
        var shell = Ui.shell
        shell.close(menu)
        action(shell)
    }
    function leave(command, title) {
        var accounts = Accounts    // the question outlives this menu
        var message = qsTr("Open applications will be closed.")
        run(function (shell) {
            shell.confirm(title, message, title, function () { accounts.sessionControl(command) })
        })
    }

    MouseArea {
        anchors.fill: parent
        onClicked: menu.closeRequested()
        onWheel: function (wheel) { wheel.accepted = true }
    }
    Rectangle {
        id: pop
        anchors { right: parent.right; rightMargin: Theme.px(44) }
        y: Math.min(Theme.px(70), parent.height - height - Theme.px(8))
        width: Theme.px(260)
        height: Math.min(column.height + Theme.px(16), parent.height - Theme.px(16))
        radius: Theme.px(22)
        color: Theme.popup
        border.width: 1
        border.color: Theme.line
        MouseArea { anchors.fill: parent }
        TvFlick {
            id: flick
            anchors { fill: parent; topMargin: Theme.px(8); bottomMargin: Theme.px(8); leftMargin: Theme.px(4); rightMargin: Theme.px(4) }
            contentWidth: width
            contentHeight: column.height
            revealMargin: Theme.px(6)
            Column {
                id: column
                x: Theme.px(4)
                width: flick.width - Theme.px(8)
                spacing: Theme.px(2)
                Row {
                    visible: menu.signedIn
                    x: Theme.px(12)
                    height: Theme.px(64)
                    spacing: Theme.px(12)
                    Avatar { account: menu.me; size: 42; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        width: column.width - Theme.px(80)
                        Label { width: parent.width; text: menu.me.name || ""; size: 15; font.weight: Font.DemiBold }
                        Label { width: parent.width; text: menu.signedIn ? menu.role() : ""; size: 12.5; color: Theme.dim }
                    }
                }
                Rectangle { visible: menu.signedIn; x: Theme.px(8); width: parent.width - Theme.px(16); height: 1; color: Theme.line }
                component Entry: Pill {
                    width: parent ? parent.width : 0
                    height: Theme.px(44)
                    radius: Theme.px(16)
                    alignLeft: true
                    flat: true
                    pad: 14
                    focusScale: 1.015
                    iconSize: 19
                }
                Entry {
                    id: switchItem
                    navId: "account:switch"; icon: "swap"; text: qsTr("Switch account"); visible: menu.signedIn
                    onActivated: menu.leave("switch", qsTr("Switch account"))
                }
                Entry {
                    navId: "account:logout"; icon: "logout"; text: qsTr("Sign out"); visible: menu.signedIn
                    onActivated: menu.leave("logout", qsTr("Sign out"))
                }
                Entry {
                    id: keyboardItem
                    navId: "account:keyboard"; icon: "keyboard"; text: qsTr("On-screen keyboard")
                    onActivated: menu.run(function (shell) { shell.openKeyboard() })
                }
                Rectangle { x: Theme.px(8); width: parent.width - Theme.px(16); height: 1; color: Theme.line }
                Entry { navId: "account:suspend"; icon: "sleep"; text: qsTr("Sleep"); onActivated: menu.run(function (s) { s.powerAction("suspend") }) }
                Entry { navId: "account:reboot"; icon: "restart"; text: qsTr("Restart"); onActivated: menu.run(function (s) { s.powerAction("reboot") }) }
                Entry { navId: "account:poweroff"; icon: "power"; text: qsTr("Shut down"); onActivated: menu.run(function (s) { s.powerAction("poweroff") }) }
            }
        }
    }
}
