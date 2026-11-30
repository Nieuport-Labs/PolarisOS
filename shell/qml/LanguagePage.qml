import QtQuick

SettingsPage {
    heading: qsTr("Language")

    Repeater {
        // language names are shown in their own language
        model: [{ id: "cs", name: "Čeština" }, { id: "en", name: "English" }]
        ActionRow {
            required property var modelData
            navId: "language:" + modelData.id
            icon: Cfg.ui.language === modelData.id ? "check" : "globe"
            label: modelData.name
            chevron: false
            onActivated: Cfg.set("ui.language", modelData.id)
        }
    }
}
