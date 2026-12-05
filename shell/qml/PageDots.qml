// Where we are on the home screen: one mark per page, the current one stretched.
import QtQuick

Column {
    id: dots
    property int count: 1
    property int current: 0
    signal chosen(int index)
    spacing: Theme.px(9)

    Repeater {
        model: dots.count
        Rectangle {
            required property int index
            width: Theme.px(6)
            height: Theme.px(index === dots.current ? 26 : 6)
            radius: width / 2
            color: index === dots.current ? "#ffffff" : Qt.rgba(1, 1, 1, 0.32)
            Behavior on height { NumberAnimation { duration: Theme.motion(200) } }
            MouseArea {
                anchors.fill: parent
                anchors.margins: -Theme.px(5)
                cursorShape: Qt.PointingHandCursor
                onClicked: dots.chosen(parent.index)
            }
        }
    }
}
