// A row of colour swatches; "custom" adds a button for any #rrggbb value.
import QtQuick

Rectangle {
    id: row
    property string navId
    property string label
    property var colors: []
    property string current
    property bool custom: false
    property bool active: true
    signal chosen(string color)
    width: parent ? parent.width : 0
    height: Theme.px(60)
    radius: Theme.px(18)
    color: Theme.card

    Label {
        x: Theme.px(18)
        width: Math.max(0, swatches.x - x - Theme.px(8))
        anchors.verticalCenter: parent.verticalCenter
        text: row.label
        size: 15
        font.weight: Font.Medium
    }
    Row {
        id: swatches
        anchors { right: parent.right; rightMargin: Theme.px(16); verticalCenter: parent.verticalCenter }
        spacing: Theme.px(14)
        Repeater {
            model: row.colors
            Focusable {
                id: swatch
                required property string modelData
                navId: row.navId + ":" + modelData
                navEnabled: row.active
                width: Theme.px(34)
                height: width
                radius: width / 2
                onActivated: row.chosen(modelData)
                Rectangle {
                    anchors.fill: parent
                    radius: width / 2
                    color: swatch.modelData
                    border.width: row.current.toLowerCase() === swatch.modelData.toLowerCase() ? Theme.px(4) : 1
                    border.color: row.current.toLowerCase() === swatch.modelData.toLowerCase() ? "#ffffff" : Qt.rgba(1, 1, 1, 0.3)
                    antialiasing: true
                }
            }
        }
        Pill {
            visible: row.custom
            navId: row.navId + ":custom"
            navEnabled: row.active
            textSize: 13
            pad: 14
            height: Theme.px(34)
            selected: row.colors.indexOf(row.current) < 0
            text: selected ? row.current : qsTr("Custom…")
            onActivated: Ui.shell.input(qsTr("Colour as #rrggbb"), row.current, {}, function (v) {
                var c = v.trim().toLowerCase()
                if (c.charAt(0) !== "#")
                    c = "#" + c
                if (/^#[0-9a-f]{6}$/.test(c))
                    row.chosen(c)
                else
                    Ui.shell.toast(qsTr("A colour looks like #4f8cff."), true)
            })
        }
    }
}
