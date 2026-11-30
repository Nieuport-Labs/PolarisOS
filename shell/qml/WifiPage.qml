import QtQuick

SettingsPage {
    id: page
    heading: "Wi-Fi"
    readonly property var wifi: Sys.wifi
    Component.onCompleted: Sys.wifiRefresh()

    function askPassword(ssid) {
        Ui.shell.input(qsTr("Password for %1").arg(ssid), "", { password: true }, function (v) {
            if (v !== "")
                Sys.wifiConnect(ssid, v)
        })
    }
    function choose(n) {
        var ssid = n.ssid
        var forget = { text: qsTr("Forget this network"), icon: "mute", action: function () { Sys.wifiForget(ssid) } }
        if (n.active) {
            Ui.shell.menu(ssid, [forget])
        } else if (n.known) {
            var options = [{ text: qsTr("Connect"), icon: "check", action: function () { Sys.wifiConnect(ssid, "") } }]
            if (n.secured)
                options.push({ text: qsTr("Enter the password again"), icon: "lock", action: function () { page.askPassword(ssid) } })
            options.push(forget)
            Ui.shell.menu(ssid, options)
        } else if (n.secured) {
            askPassword(ssid)
        } else {
            Sys.wifiConnect(ssid, "")
        }
    }

    Notice { visible: page.wifi.error !== ""; warning: true; text: page.wifi.error }
    ActionRow {
        navId: "wifi:power"
        visible: page.wifi.available
        label: "Wi-Fi"
        toggle: true
        on: page.wifi.enabled
        onActivated: Sys.wifiSetEnabled(!page.wifi.enabled)
    }
    ActionRow {
        navId: "wifi:refresh"
        label: !page.wifi.available ? qsTr("Try again") : qsTr("Search for networks")
        value: page.wifi.busy ? qsTr("Working…") : ""
        onActivated: Sys.wifiRefresh()
    }
    Notice {
        visible: page.wifi.available && page.wifi.enabled && !page.wifi.busy && page.wifi.networks.length === 0
        text: qsTr("No networks found.")
    }
    Repeater {
        model: page.wifi.networks
        ActionRow {
            required property var modelData
            navId: "net:" + modelData.ssid
            icon: modelData.secured ? "lock" : "wifi"
            label: modelData.ssid
            description: page.wifi.connecting === modelData.ssid ? qsTr("Connecting…")
                       : modelData.active ? qsTr("Connected")
                       : modelData.known ? qsTr("Saved network")
                       : modelData.secured ? qsTr("Secured") : qsTr("Open network")
            value: modelData.signal + " %"
            onActivated: page.choose(modelData)
        }
    }
}
