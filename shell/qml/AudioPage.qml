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
    // An output (HDMI for example) only appears while its profile is active; this is the way
    // to switch to it when the TV was not detected.
    Repeater {
        model: page.audio.cards || []
        Column {
            id: card
            required property var modelData
            width: page.width
            spacing: Theme.px(8)
            Notice { text: qsTr("Sound card: %1").arg(card.modelData.description) }
            Repeater {
                model: card.modelData.profiles
                ActionRow {
                    required property var modelData
                    navId: "profile:" + card.modelData.name + ":" + modelData.name
                    icon: modelData.active ? "check" : "volume"
                    label: modelData.description !== "" ? modelData.description : modelData.name
                    value: modelData.active ? qsTr("In use") : (modelData.available ? "" : qsTr("not detected"))
                    chevron: false
                    onActivated: Sys.audioSetProfile(card.modelData.name, modelData.name)
                }
            }
        }
    }
}
