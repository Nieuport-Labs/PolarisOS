// Version and device, language, power and the credit.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("System")

    Row {
        spacing: Theme.px(24)
        leftPadding: Theme.px(4)
        Logo { size: 44; anchors.verticalCenter: parent.verticalCenter }
        Credit { size: 22; anchors.verticalCenter: parent.verticalCenter }
    }
    ChoiceRow {
        navId: "language"
        label: qsTr("Language")
        // language names are shown in their own language
        options: [{ value: "cs", label: "Čeština" }, { value: "en", label: "English" }]
        current: Cfg.ui.language
        onChosen: function (v) {
            Cfg.set("ui.language", v)
            // the login screen follows the administrator
            if (Accounts.me.admin === true)
                Picture.setDeviceLanguage(v)
        }
    }
    Row {
        spacing: Theme.px(10)
        topPadding: Theme.px(4)
        bottomPadding: Theme.px(4)
        leftPadding: Theme.px(4)
        Pill { navId: "system:suspend"; icon: "sleep"; text: qsTr("Sleep"); onActivated: Ui.shell.powerAction("suspend") }
        Pill { navId: "system:reboot"; icon: "restart"; text: qsTr("Restart"); onActivated: Ui.shell.powerAction("reboot") }
        Pill { navId: "system:poweroff"; icon: "power"; text: qsTr("Shut down"); onActivated: Ui.shell.powerAction("poweroff") }
    }
    Rectangle {
        width: parent.width
        height: table.height + Theme.px(20)
        radius: Theme.px(18)
        color: Theme.card
        Column {
            id: table
            x: Theme.px(18)
            y: Theme.px(10)
            width: parent.width - Theme.px(36)
            spacing: Theme.px(4)
            Repeater {
                model: [{ label: qsTr("Version"), value: Host.version }].concat(Sys.about()).concat([
                    { label: qsTr("Compositor"), value: Comp.connected ? qsTr("connected") : qsTr("not running") },
                    { label: qsTr("Settings file"), value: Cfg.path }
                ])
                Item {
                    required property var modelData
                    width: table.width
                    height: Theme.px(22)
                    Label { text: parent.modelData.label || ""; size: 13; color: Theme.dim; width: Theme.px(170); height: parent.height }
                    Label {
                        x: Theme.px(180)
                        width: parent.width - x
                        height: parent.height
                        text: parent.modelData.value || ""
                        size: 13
                        elide: Text.ElideMiddle
                    }
                }
            }
        }
    }
}
