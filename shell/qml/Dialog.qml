// Centred card over a dimmed screen; scrolls if it ever does not fit.
import QtQuick

NavScope {
    id: dialog
    anchors.fill: parent
    property string title
    property real cardWidth: 520
    property bool atBottom: false        // a panel above the bottom edge instead of a centred card
    default property alias content: column.data

    Rectangle { anchors.fill: parent; color: Qt.rgba(0, 0, 0, 0.66) }
    MouseArea {
        anchors.fill: parent
        onClicked: dialog.closeRequested()
        onWheel: function (wheel) { wheel.accepted = true }
    }
    Rectangle {
        id: card
        x: Math.round((parent.width - width) / 2)
        y: Math.round(dialog.atBottom ? parent.height - height - Theme.px(20) : (parent.height - height) / 2)
        width: Math.min(Theme.px(dialog.cardWidth), parent.width - Theme.px(40))
        height: Math.min(column.height + Theme.px(48), parent.height - Theme.px(40))
        radius: Theme.px(28)
        color: Theme.popup
        border.width: 1
        border.color: Theme.line
        MouseArea { anchors.fill: parent }
        TvFlick {
            id: flick
            anchors { fill: parent; margins: Theme.px(10) }
            contentWidth: width
            contentHeight: column.height + Theme.px(28)
            Column {
                id: column
                x: Theme.px(16)
                y: Theme.px(14)
                width: flick.width - Theme.px(32)
                spacing: Theme.px(10)
                Label {
                    visible: dialog.title !== ""
                    width: parent.width
                    text: dialog.title
                    display: true
                    size: 23
                    font.weight: Font.DemiBold
                    bottomPadding: Theme.px(4)
                }
            }
        }
    }
}
