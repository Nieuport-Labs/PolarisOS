// The first thing after boot: who is going to watch?
import QtQuick

NavScope {
    id: picker
    readonly property var shell: Ui.shell
    readonly property var accounts: Accounts.list
    property string lastAccount: ""
    readonly property bool ready: Accounts.loaded && Accounts.available
    defaultItem: {
        if (!ready)
            return retry
        var count = people.count
        for (var i = 0; i < count; ++i) {
            var card = people.itemAt(i)
            if (card && card.account.id === lastAccount)
                return card
        }
        return count ? people.itemAt(0) : addCard
    }
    property int known: 0
    onAccountsChanged: {
        // the first accounts have just appeared: "Add account" was only focused for want of anything else
        if (known === 0 && accounts.length > 0) {
            lastNavId = ""
            lastItem = null
        }
        known = accounts.length
        if (activeFocus && lastNavId.indexOf("person:") !== 0)
            Qt.callLater(function () { if (picker.activeFocus) picker.restore() })
    }
    onReadyChanged: Qt.callLater(function () { if (picker.activeFocus) picker.focusDefault() })
    // there is nowhere to go back to
    backHandler: function () { return true }

    function environment() {
        if (!shell || !shell.sessionName)
            return "PolarisOS"
        if (shell.sessionChoice !== "")
            return shell.sessionName(shell.sessionChoice)
        var account = Accounts.account(lastAccount)
        return shell.sessionName(account.session || "polaris")
    }

    GreeterBackground { anchors.fill: parent }

    Column {
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; verticalCenterOffset: -Theme.px(14) }
        spacing: Theme.px(26)
        Label {
            width: parent.width - Theme.px(80)
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            text: picker.ready || !Accounts.loaded ? qsTr("Choose an account") : qsTr("Accounts are not available")
            display: true
            size: 34
            font.weight: Font.DemiBold
        }
        TvFlick {
            id: flick
            visible: picker.ready
            width: Math.min(parent.width, row.width)
            height: row.height
            anchors.horizontalCenter: parent.horizontalCenter
            contentWidth: row.width
            contentHeight: height
            revealMargin: Theme.px(40)
            Row {
                id: row
                padding: Theme.px(14)
                spacing: Theme.px(26)
                Repeater {
                    id: people
                    model: picker.accounts
                    PersonCard {
                        required property var modelData
                        account: modelData
                        navId: "person:" + modelData.id
                        detail: modelData.locked_for > 0 ? qsTr("Locked for %1").arg(Accounts.waitText(modelData.locked_for))
                              : modelData.has_pin ? qsTr("PIN protected")
                              : picker.shell && picker.shell.roleName ? picker.shell.roleName(modelData) : ""
                        onActiveFocusChanged: if (activeFocus) picker.lastAccount = modelData.id
                        onActivated: Ui.shell.choose(modelData)
                    }
                }
                PersonCard {
                    id: addCard
                    navId: "login:add"
                    add: true
                    name: qsTr("Add account")
                    detail: qsTr("New profile")
                    onActivated: Ui.shell.open("accountform")
                }
            }
        }
        Label {
            visible: Accounts.loaded && !Accounts.available
            width: Math.min(parent.width - Theme.px(80), Theme.px(640))
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: Theme.warn
            text: Accounts.error
        }
        Pill {
            id: retry
            navId: "login:retry"
            visible: !picker.ready
            anchors.horizontalCenter: parent.horizontalCenter
            text: qsTr("Try again")
            onActivated: Accounts.refresh()
        }
    }

    Pill {
        navId: "login:session"
        visible: picker.ready
        anchors { left: parent.left; bottom: parent.bottom; leftMargin: Theme.px(44); bottomMargin: Theme.px(34) }
        height: Theme.px(44)
        radius: Theme.px(16)
        width: Math.min(implicitWidth, picker.width * 0.6)
        text: qsTr("Environment: %1").arg(picker.environment())
        onActivated: Ui.shell.open("sessions", { current: picker.shell.sessionChoice !== "" ? picker.shell.sessionChoice
                                                          : Accounts.account(picker.lastAccount).session || "polaris" })
    }
    Row {
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: Theme.px(44); bottomMargin: Theme.px(34) }
        spacing: Theme.px(10)
        Pill {
            navId: "login:suspend"
            width: Theme.px(44); height: width; pad: 0; iconSize: 21; icon: "sleep"
            Accessible.name: qsTr("Sleep")
            onActivated: Ui.shell.powerAction("suspend")
        }
        Pill {
            navId: "login:power"
            width: Theme.px(44); height: width; pad: 0; iconSize: 21; icon: "power"
            Accessible.name: qsTr("Power")
            onActivated: Ui.shell.menu(qsTr("Power"), [
                { text: qsTr("Restart"), icon: "restart", action: function () { Ui.shell.powerAction("reboot") } },
                { text: qsTr("Shut down"), icon: "power", action: function () { Ui.shell.powerAction("poweroff") } }
            ])
        }
    }
}
