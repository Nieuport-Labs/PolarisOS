import QtQuick

SettingsPage {
    heading: qsTr("Power")

    ActionRow { navId: "power:suspend"; icon: "sleep"; label: qsTr("Sleep"); onActivated: Ui.shell.powerAction("suspend") }
    ActionRow { navId: "power:reboot"; icon: "restart"; label: qsTr("Restart"); onActivated: Ui.shell.powerAction("reboot") }
    ActionRow { navId: "power:poweroff"; icon: "power"; label: qsTr("Shut down"); onActivated: Ui.shell.powerAction("poweroff") }
}
