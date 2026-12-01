// A label and a segmented choice: options [{ value, label }].
import QtQuick

Rectangle {
    id: row
    property string navId
    property string label
    property var options: []
    property var current
    property bool enabledChoice: true
    signal chosen(var value)
    width: parent ? parent.width : 0
    height: Math.max(Theme.px(54), flow.height + Theme.px(16))
    radius: Theme.px(18)
    color: Theme.card

    Label {
        x: Theme.px(18)
        width: Math.max(0, flow.x - x - Theme.px(10))
        anchors.verticalCenter: parent.verticalCenter
        text: row.label
        size: 15
        font.weight: Font.Medium
        wrapMode: Text.WordWrap
        maximumLineCount: 2
    }
    Flow {
        id: flow
        anchors { right: parent.right; rightMargin: Theme.px(14); verticalCenter: parent.verticalCenter }
        // as narrow as the pills allow, at most 70 % of the row
        width: Math.min(row.width * 0.7, natural)
        property real natural: 0
        spacing: Theme.px(10)
        function measure() {
            var total = 0
            for (var i = 0; i < repeater.count; ++i) {
                var item = repeater.itemAt(i)
                if (item)
                    total += item.width + (i ? spacing : 0)
            }
            natural = total + 1
        }
        Repeater {
            id: repeater
            model: row.options
            onItemAdded: flow.measure()
            Pill {
                required property var modelData
                navId: row.navId + ":" + modelData.value
                text: modelData.label
                textSize: 13
                pad: 15
                height: Theme.px(38)
                navEnabled: row.enabledChoice
                selected: row.current === modelData.value
                onWidthChanged: Qt.callLater(flow.measure)
                onActivated: row.chosen(modelData.value)
            }
        }
    }
}
