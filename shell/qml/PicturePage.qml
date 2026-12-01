// Overscan per side, calibration pattern and what surrounds the picture.
import QtQuick

SettingsPage {
    id: page
    // the picture is shared by everybody: a child account may not change it
    readonly property bool locked: Accounts.me.child === true
    heading: qsTr("Picture and edges")
    preferred: locked ? null : wizard
    Component.onDestruction: Picture.setCalibration(false)

    Notice {
        visible: page.heading !== ""          // the setup wizard explains this itself
        text: qsTr("If your TV cuts off the edges, move each side inwards. Values are in screen pixels (%1 × %2) and apply immediately.")
              .arg(Picture.outputSize.width).arg(Picture.outputSize.height)
    }
    Notice {
        visible: page.locked
        warning: true
        text: qsTr("The picture belongs to the whole device. An adult account can change it.")
    }
    Notice {
        visible: !Comp.connected
        warning: true
        text: qsTr("The Polaris compositor is not running. Values are saved and used at the next start.")
    }
    ActionRow {
        id: wizard
        navId: "picture:wizard"
        navEnabled: !page.locked
        icon: "display"
        label: qsTr("Guided setup")
        description: qsTr("Adjust one edge after another with the arrows.")
        onActivated: Ui.shell.open("wizard")
    }
    Repeater {
        model: [
            { side: "top", name: qsTr("Top") }, { side: "right", name: qsTr("Right") },
            { side: "bottom", name: qsTr("Bottom") }, { side: "left", name: qsTr("Left") }
        ]
        StepperRow {
            required property var modelData
            navId: "overscan:" + modelData.side
            label: modelData.name
            valueText: Picture.overscan[modelData.side] + " px"
            active: !page.locked
            onStep: function (delta) { Picture.adjust(modelData.side, delta) }
        }
    }
    Row {
        spacing: Theme.px(12)
        leftPadding: Theme.px(4)
        topPadding: Theme.px(2)
        bottomPadding: Theme.px(2)
        Pill { navId: "overscan:all-"; navEnabled: !page.locked; textSize: 13; text: qsTr("All sides −10"); onActivated: Picture.adjustAll(-10) }
        Pill { navId: "overscan:all+"; navEnabled: !page.locked; textSize: 13; text: qsTr("All sides +10"); onActivated: Picture.adjustAll(10) }
        Pill { navId: "overscan:reset"; navEnabled: !page.locked; textSize: 13; text: qsTr("Reset"); onActivated: Picture.reset() }
    }
    ActionRow {
        navId: "picture:calibration"
        label: qsTr("Calibration pattern")
        description: qsTr("Shows a frame and corner arrows on the edge of the picture.")
        toggle: true
        on: Picture.calibration
        navEnabled: Comp.connected && !page.locked
        onActivated: Picture.setCalibration(!Picture.calibration)
    }
    ChoiceRow {
        navId: "surround"
        label: qsTr("Around the picture")
        options: [{ value: "black", label: qsTr("Black") }, { value: "color", label: qsTr("Colour") },
                  { value: "blur", label: qsTr("Blurred wallpaper") }]
        current: Picture.surround.mode
        enabledChoice: !page.locked
        onChosen: function (v) { Picture.setSurroundMode(v) }
    }
    SwatchRow {
        visible: Picture.surround.mode === "color"
        active: !page.locked
        navId: "surroundColor"
        label: qsTr("Surround colour")
        colors: ["#2a1d14", "#101a2e", "#0f231d", "#23122a", "#1d1f24"]
        current: Picture.surround.color
        custom: true
        onChosen: function (c) { Picture.setSurroundColor(c) }
    }
}
