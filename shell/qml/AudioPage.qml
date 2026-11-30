import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Sound")
    readonly property var audio: Sys.audio
    Component.onCompleted: Sys.audioRefresh()

    Notice { visible: page.audio.error !== ""; warning: true; text: page.audio.error }
    ActionRow {
        navId: "audio:retry"
        visible: !page.audio.available
        label: qsTr("Try again")
        onActivated: Sys.audioRefresh()
    }
    StepperRow {
        visible: page.audio.available
        navId: "audio:volume"
        label: qsTr("Volume")
        valueText: page.audio.volume + " %"
        coarse: 10
        fine: 2
        onStep: function (delta) { Sys.audioStep(delta) }
    }
    ActionRow {
        navId: "audio:mute"
        visible: page.audio.available
        label: qsTr("Mute")
        toggle: true
        on: page.audio.muted
        onActivated: Sys.audioToggleMute()
    }
    Notice { visible: page.audio.sinks.length > 0; text: qsTr("Audio output") }
    Repeater {
        model: page.audio.sinks
        ActionRow {
            required property var modelData
            navId: "sink:" + modelData.id
            icon: modelData.isDefault ? "check" : "volume"
            label: modelData.name
            value: modelData.isDefault ? qsTr("In use") : ""
            chevron: false
            onActivated: Sys.audioSetDefault(modelData.id)
        }
    }
}
