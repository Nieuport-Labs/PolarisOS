import QtQuick

SettingsPage {
    id: page
    heading: "Bluetooth"
    readonly property var bt: Sys.bluetooth
    Component.onCompleted: Sys.btRefresh()

    function choose(d) {
        var mac = d.mac
        function entry(text, icon, action) {
            return { text: text, icon: icon, action: function () { Sys.btAction(action, mac) } }
        }
        var options = []
        if (d.connected)
            options.push(entry(qsTr("Disconnect"), "mute", "disconnect"))
        else if (d.paired)
            options.push(entry(qsTr("Connect"), "check", "connect"))
        else
            options.push(entry(qsTr("Pair and connect"), "plus", "pair"))
        if (d.paired)
            options.push(entry(qsTr("Remove device"), "power", "remove"))
        Ui.shell.menu(d.name, options)
    }

    Notice { visible: page.bt.error !== ""; warning: true; text: page.bt.error }
    ActionRow {
        navId: "bt:power"
        visible: page.bt.available
        label: "Bluetooth"
        toggle: true
        on: page.bt.powered
        onActivated: Sys.btSetPowered(!page.bt.powered)
    }
    ActionRow {
        navId: "bt:scan"
        visible: page.bt.available && page.bt.powered
        label: qsTr("Search for devices")
        description: qsTr("Put the device into pairing mode first.")
        value: page.bt.scanning ? qsTr("Searching…") : page.bt.busy ? qsTr("Working…") : ""
        onActivated: Sys.btScan()
    }
    ActionRow {
        navId: "bt:retry"
        visible: !page.bt.available
        label: qsTr("Try again")
        onActivated: Sys.btRefresh()
    }
    Repeater {
        model: page.bt.powered ? page.bt.devices : []
        ActionRow {
            required property var modelData
            navId: "bt:" + modelData.mac
            icon: "bluetooth"
            label: modelData.name
            description: modelData.connected ? qsTr("Connected") : modelData.paired ? qsTr("Paired") : modelData.mac
            onActivated: page.choose(modelData)
        }
    }
}
