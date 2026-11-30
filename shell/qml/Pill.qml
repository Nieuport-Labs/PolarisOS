// Rounded button. "selected" marks the current choice, "primary" the main action.
import QtQuick

Focusable {
    id: pill
    property string text
    property string icon
    property bool primary: false
    property bool selected: false
    property bool flat: false
    property bool alignLeft: false
    property real textSize: 15
    property real pad: 18
    property color fill: selected ? Theme.accent : primary ? "#ffffff" : flat ? "transparent" : Theme.chip
    readonly property color ink: selected ? Theme.onAccent : primary ? Theme.night : Theme.text
    readonly property real iconSpace: icon !== "" ? Theme.px(textSize + 4) + (text !== "" ? row.spacing : 0) : 0
    implicitWidth: Math.ceil(iconSpace + (text !== "" ? label.implicitWidth : 0)) + Theme.px(pad) * 2
    implicitHeight: Theme.px(textSize + 25)
    width: implicitWidth
    height: implicitHeight
    radius: height / 2
    focusScale: width > Theme.px(300) ? 1.025 : 1.06

    Rectangle { anchors.fill: parent; radius: pill.radius; color: pill.fill; antialiasing: true }
    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        x: pill.alignLeft ? Theme.px(pill.pad) : Math.round((parent.width - width) / 2)
        spacing: Theme.px(9)
        Icon {
            visible: pill.icon !== ""
            name: pill.icon
            tint: pill.ink
            size: pill.textSize + 4
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            id: label
            visible: pill.text !== ""
            text: pill.text
            color: pill.ink
            size: pill.textSize
            font.weight: Font.DemiBold
            width: Math.min(Math.ceil(implicitWidth), Math.max(0, pill.width - Theme.px(pill.pad) * 2 - pill.iconSpace))
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
