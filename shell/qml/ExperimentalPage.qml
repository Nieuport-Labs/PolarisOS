import QtQuick

SettingsPage {
    heading: qsTr("Experimental features")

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
