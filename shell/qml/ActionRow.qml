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
    width: parent ? parent.width : 0
    height: Math.max(Theme.px(50), texts.height + Theme.px(18))
    radius: Theme.px(12)
    focusScale: 1 + Math.min(0.012, Theme.px(10) / Math.max(1, width))

    Rectangle { anchors.fill: parent; radius: row.radius; color: row.activeFocus ? Qt.rgba(1, 1, 1, 0.14) : Theme.card }
    Icon {
        id: glyph
        visible: row.icon !== ""
        name: row.icon
        size: 20
        x: Theme.px(16)
        anchors.verticalCenter: parent.verticalCenter
    }
    Column {
        id: texts
        x: Theme.px(row.icon !== "" ? 48 : 16)
        anchors.verticalCenter: parent.verticalCenter
        width: Math.max(0, row.width - x - right.width - Theme.px(28))
        spacing: Theme.px(2)
        Label { width: parent.width; text: row.label; size: 16; font.weight: Font.DemiBold }
        Label {
            visible: row.description !== ""
            width: parent.width
            text: row.description
            size: 12
            color: Theme.dim
            wrapMode: Text.WordWrap
        }
    }
    Row {
        id: right
        anchors { right: parent.right; rightMargin: Theme.px(16); verticalCenter: parent.verticalCenter }
        spacing: Theme.px(12)
        Label {
            visible: row.value !== ""
            text: row.value
            size: 14
            color: Theme.dim
            width: Math.min(implicitWidth, row.width * 0.5)
            anchors.verticalCenter: parent.verticalCenter
        }
        Label {
            visible: row.toggle
            text: row.on ? qsTr("On") : qsTr("Off")
            size: 13
            color: Theme.dim
            anchors.verticalCenter: parent.verticalCenter
        }
        Rectangle {
            visible: row.toggle
            width: Theme.px(46)
            height: Theme.px(26)
            radius: height / 2
            color: row.on ? Theme.accent : Qt.rgba(1, 1, 1, 0.18)
            anchors.verticalCenter: parent.verticalCenter
            Rectangle {
                width: Theme.px(20)
                height: width
                radius: width / 2
                y: Theme.px(3)
                x: row.on ? parent.width - width - Theme.px(3) : Theme.px(3)
                color: row.on ? "#ffffff" : "#d5dae6"
                Behavior on x { NumberAnimation { duration: 120 } }
            }
        }
        Label { visible: row.chevron; text: "›"; size: 24; color: Theme.dim; anchors.verticalCenter: parent.verticalCenter }
    }
}
