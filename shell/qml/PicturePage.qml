// Overscan per side, calibration pattern and what surrounds the picture.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Picture and edges")
    preferred: wizard
    Component.onDestruction: Picture.setCalibration(false)

    Notice {
        text: qsTr("If your TV cuts off the edges, move each side inwards. Values are in screen pixels (%1 × %2) and apply immediately.")
              .arg(Picture.outputSize.width).arg(Picture.outputSize.height)
    }
    Notice {
        visible: !Comp.connected
        warning: true
        text: qsTr("The Polaris compositor is not running. Values are saved and used at the next start.")
    }
    ActionRow {
        id: wizard
        navId: "picture:wizard"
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
            valueText: Cfg.overscan[modelData.side] + " px"
            onStep: function (delta) { Picture.adjust(modelData.side, delta) }
        }
    }
    Row {
        spacing: Theme.px(12)
        leftPadding: Theme.px(4)
        topPadding: Theme.px(2)
        bottomPadding: Theme.px(2)
        Pill { navId: "overscan:all-"; textSize: 13; text: qsTr("All sides −10"); onActivated: Picture.adjustAll(-10) }
        Pill { navId: "overscan:all+"; textSize: 13; text: qsTr("All sides +10"); onActivated: Picture.adjustAll(10) }
        Pill { navId: "overscan:reset"; textSize: 13; text: qsTr("Reset"); onActivated: Picture.reset() }
    }
    ActionRow {
        navId: "picture:calibration"
        label: qsTr("Calibration pattern")
        description: qsTr("Shows a frame and corner arrows on the edge of the picture.")
        toggle: true
        on: Picture.calibration
        navEnabled: Comp.connected
        onActivated: Picture.setCalibration(!Picture.calibration)
    }
    ChoiceRow {
        navId: "surround"
        label: qsTr("Around the picture")
        options: [{ value: "black", label: qsTr("Black") }, { value: "color", label: qsTr("Colour") },
                  { value: "blur", label: qsTr("Blurred wallpaper") }]
        current: Cfg.surround.mode
        onChosen: function (v) { Picture.setSurroundMode(v) }
    }
    SwatchRow {
        visible: Cfg.surround.mode === "color"
        navId: "surroundColor"
        label: qsTr("Surround colour")
        colors: ["#2a1d14", "#101a2e", "#0f231d", "#23122a", "#1d1f24"]
        current: Cfg.surround.color
        custom: true
        onChosen: function (c) { Picture.setSurroundColor(c) }
    }
}
