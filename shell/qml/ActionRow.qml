// Full width setting that does something when chosen; optionally with a switch.
import QtQuick

Focusable {
    id: row
    property string label
    property string description
    property string value
    property string icon
    property bool toggle: false
    property bool on: false
    property bool chevron: !toggle
    readonly property color ink: activeFocus ? Theme.ink : Theme.text
    readonly property color faint: activeFocus ? "#3b3e45" : Theme.dim
    width: parent ? parent.width : 0
    height: Math.max(Theme.px(54), texts.height + Theme.px(18))
    ring: false
    focusScale: 1 + Math.min(0.012, Theme.px(10) / Math.max(1, width))

    Rectangle { anchors.fill: parent; radius: row.radius; color: row.activeFocus ? Theme.light : Theme.card }
    Icon {
        id: glyph
        visible: row.icon !== ""
        name: row.icon
        tint: row.ink
        size: 20
        x: Theme.px(18)
        anchors.verticalCenter: parent.verticalCenter
    }
    Column {
        id: texts
        x: Theme.px(row.icon !== "" ? 50 : 18)
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(0, row.width - x - right.width - Theme.px(30))
        spacing: Theme.px(2)
        Label { width: parent.width; text: row.label; size: 15; color: row.ink; font.weight: Font.Medium }
        Label {
            visible: row.description !== ""
            width: parent.width
            text: row.description
            size: 12
            color: row.faint
            wrapMode: Text.WordWrap
        }
    }
    Row {
        id: right
        anchors { right: parent.right; rightMargin: Theme.px(18); verticalCenter: parent.verticalCenter }
        spacing: Theme.px(12)
        Label {
            visible: row.value !== ""
            text: row.value
            size: 15
            color: row.faint
            width: Math.min(implicitWidth, row.width * 0.5)
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            visible: row.toggle
            text: row.on ? qsTr("On") : qsTr("Off")
            size: 14
            color: row.faint
            anchors.verticalCenter: parent.verticalCenter
        }
        Rectangle {
            visible: row.toggle
            width: Theme.px(46)
            height: Theme.px(26)
            radius: height / 2
            color: row.on ? Theme.accent : row.activeFocus ? "#b9bcc3" : Qt.rgba(1, 1, 1, 0.16)
            anchors.verticalCenter: parent.verticalCenter
            Rectangle {
                width: Theme.px(20)
                height: width
                radius: width / 2
                y: Theme.px(3)
                x: row.on ? parent.width - width - Theme.px(3) : Theme.px(3)
                color: "#ffffff"
                Behavior on x { NumberAnimation { duration: Theme.motion(120) } }
            }
        }
        Label { visible: row.chevron; text: "›"; size: 24; color: row.faint; anchors.verticalCenter: parent.verticalCenter }
    }
}
