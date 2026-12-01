// Rounded button. Focus turns it light; "selected" marks the current choice.
import QtQuick

Focusable {
    id: pill
    property string text
    property string icon
    property string note                 // small text at the right end
    property bool primary: false         // the main action of a screen
    property bool selected: false
    property bool flat: false
    property bool alignLeft: false
    property real textSize: 15
    property real pad: 20
    property real iconSize: textSize + 4
    property color selectedFill: Theme.accent
    readonly property bool accented: selected && selectedFill === Theme.accent
    property color fill: activeFocus ? Theme.light : selected ? selectedFill
                       : primary ? Qt.rgba(1, 1, 1, 0.17) : flat ? "transparent" : Theme.chip
    readonly property color ink: activeFocus ? Theme.ink : accented ? Theme.onAccent
                               : flat && !selected ? Theme.soft : Theme.text
    readonly property real iconSpace: icon !== "" ? Theme.px(iconSize) + (text !== "" ? row.spacing : 0) : 0
    readonly property real noteSpace: note !== "" ? noteLabel.width + Theme.px(12) : 0
    implicitWidth: Math.ceil(iconSpace + noteSpace + (text !== "" ? label.implicitWidth : 0)) + Theme.px(pad) * 2
    implicitHeight: Theme.px(textSize + 29)
    width: implicitWidth
    height: implicitHeight
    radius: height / 2
    ring: false
    focusScale: width > Theme.px(250) ? 1.015 : 1.04

    Rectangle {
        anchors.fill: parent
        radius: pill.radius
        color: pill.fill
        border.width: pill.activeFocus && pill.accented ? Theme.px(3) : 0
        border.color: Theme.accent
        antialiasing: true
    }
    Row {
        id: row
        anchors.verticalCenter: parent.verticalCenter
        x: pill.alignLeft ? Theme.px(pill.pad) : Math.round((parent.width - width) / 2)
        spacing: Theme.px(10)
        Icon {
            visible: pill.icon !== ""
            name: pill.icon
            tint: pill.ink
            size: pill.iconSize
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            id: label
            visible: pill.text !== ""
            text: pill.text
            color: pill.ink
            size: pill.textSize
            font.weight: Font.DemiBold
            width: Math.min(Math.ceil(implicitWidth),
                            Math.max(0, pill.width - Theme.px(pill.pad) * 2 - pill.iconSpace - pill.noteSpace))
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    Label {
        id: noteLabel
        visible: pill.note !== ""
        text: pill.note
        color: pill.ink
        opacity: 0.65
        size: pill.textSize - 2
        width: Math.min(Math.ceil(implicitWidth), pill.width * 0.55)
        anchors { right: parent.right; rightMargin: Theme.px(pill.pad); verticalCenter: parent.verticalCenter }
    }
}
