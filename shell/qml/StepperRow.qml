// Value with coarse and fine steps in both directions.
import QtQuick

Rectangle {
    id: row
    property string navId
    property string label
    property string valueText
    property int coarse: 10
    property int fine: 1
    property bool active: true
    signal step(int delta)
    width: parent ? parent.width : 0
    height: Theme.px(54)
    radius: Theme.px(18)
    color: Theme.card

    Label {
        x: Theme.px(18)
        width: Math.max(0, controls.x - x - Theme.px(8))
        anchors.verticalCenter: parent.verticalCenter
        text: row.label
        size: 15
        font.weight: Font.Medium
    }
    Row {
        id: controls
        anchors { right: parent.right; rightMargin: Theme.px(14); verticalCenter: parent.verticalCenter }
        spacing: Theme.px(10)
        Pill { navId: row.navId + ":--"; text: "−" + row.coarse; textSize: 13; pad: 4; width: Theme.px(56); navEnabled: row.active; onActivated: row.step(-row.coarse) }
        Pill { navId: row.navId + ":-"; text: "−" + row.fine; textSize: 13; pad: 4; width: Theme.px(48); navEnabled: row.active; onActivated: row.step(-row.fine) }
        Label {
            text: row.valueText
            width: Theme.px(84)
            horizontalAlignment: Text.AlignHCenter
            anchors.verticalCenter: parent.verticalCenter
            size: 17
            font.weight: Font.Bold
        }
        Pill { navId: row.navId + ":+"; text: "+" + row.fine; textSize: 13; pad: 4; width: Theme.px(48); navEnabled: row.active; onActivated: row.step(row.fine) }
        Pill { navId: row.navId + ":++"; text: "+" + row.coarse; textSize: 13; pad: 4; width: Theme.px(56); navEnabled: row.active; onActivated: row.step(row.coarse) }
    }
}
