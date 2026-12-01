// Phone as a remote control: switch, address, PIN and QR code from polaris-inputd.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Controllers")

    Timer {
        interval: 1500
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: Host.refreshRemote()
    }

    ActionRow {
        navId: "remote:phone"
        icon: "phone"
        label: qsTr("Phone as a remote")
        description: qsTr("Control PolarisOS and type text from a phone on the same network.")
        toggle: true
        on: Cfg.remote.phone
        onActivated: Cfg.set("remote.phone", !Cfg.remote.phone)
    }
    Notice {
        visible: Cfg.remote.phone && Host.remoteUrl === ""
        warning: true
        text: qsTr("Waiting for the remote control service (polaris-inputd)…")
    }
    Rectangle {
        visible: Cfg.remote.phone && Host.remoteUrl !== ""
        width: parent.width
        height: Theme.px(212)
        radius: Theme.px(14)
        color: Theme.card
        Image {
            id: code
            visible: Host.remoteQr !== ""
            x: Theme.px(16)
            anchors.verticalCenter: parent.verticalCenter
            width: Theme.px(180)
            height: width
            sourceSize: Qt.size(width, height)
            source: Host.remoteQr
            smooth: false
        }
        Column {
            anchors { left: code.visible ? code.right : parent.left; leftMargin: Theme.px(24); right: parent.right; rightMargin: Theme.px(16); verticalCenter: parent.verticalCenter }
            spacing: Theme.px(4)
            Label { width: parent.width; text: qsTr("Open this address on your phone"); size: 13; color: Theme.dim }
            Label { width: parent.width; text: Host.remoteUrl; size: 20; font.weight: Font.Bold; wrapMode: Text.WrapAnywhere; elide: Text.ElideNone }
            Item { width: 1; height: Theme.px(10) }
            Label { text: "PIN"; size: 13; color: Theme.dim }
            Label { width: parent.width; text: Host.remotePin; display: true; size: 44; font.weight: Font.Bold; font.letterSpacing: Theme.px(6) }
        }
    }
    ChoiceRow {
        navId: "hotcorner"
        label: qsTr("Hot corner for the mouse")
        options: [{ value: "top-left", label: qsTr("Top left") }, { value: "top-right", label: qsTr("Top right") },
                  { value: "off", label: qsTr("Off") }]
        current: Cfg.ui.hotCorner
        onChosen: function (v) { Cfg.set("ui.hotCorner", v) }
    }
    Notice {
        text: qsTr("Rest the pointer in this corner for a moment to see running applications, Home and the keyboard, even over a full screen application.")
    }
    Notice {
        text: qsTr("A keyboard works too: arrows, Enter, Esc, the Home key and the Menu key.")
    }
    Label {
        width: parent.width
        height: Theme.px(34)
        verticalAlignment: Text.AlignBottom
        text: qsTr("Experimental features")
        size: 14
        font.weight: Font.DemiBold
    }
    Notice {
        warning: true
        text: qsTr("Experimental: these may not work with your equipment. Both need HDMI-CEC hardware. Most PC graphics cards, including Intel Skylake, have no CEC; a USB-CEC adapter is usually required.")
    }
    ActionRow {
        navId: "experimental:cec"
        icon: "flask"
        label: qsTr("TV remote over HDMI-CEC (experimental)")
        description: qsTr("Control PolarisOS with the remote of your TV. Needs CEC hardware.")
        toggle: true
        on: Cfg.experimental.cec
        onActivated: Cfg.set("experimental.cec", !Cfg.experimental.cec)
    }
    ActionRow {
        navId: "experimental:power"
        icon: "flask"
        label: qsTr("Sleep and wake with the TV (experimental)")
        description: qsTr("Turns the device and the TV on and off together. Needs CEC hardware.")
        toggle: true
        on: Cfg.experimental.cecPowerSync
        onActivated: Cfg.set("experimental.cecPowerSync", !Cfg.experimental.cecPowerSync)
    }
}
