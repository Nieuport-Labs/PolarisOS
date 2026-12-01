// One account (or "add account") as a card with a round picture.
import QtQuick

Focusable {
    id: card
    property var account: ({})
    property string name: account.name || ""
    property string detail: ""
    property bool add: false
    width: Theme.px(168)
    height: Theme.px(196)
    radius: Theme.px(28)
    focusScale: 1.05

    Rectangle {
        anchors.fill: parent
        radius: card.radius
        color: card.activeFocus ? Theme.raised : "transparent"
    }
    Column {
        anchors { top: parent.top; topMargin: Theme.px(22); horizontalCenter: parent.horizontalCenter }
        width: parent.width - Theme.px(16)
        spacing: Theme.px(10)
        Item {
            width: Theme.px(96)
            height: width
            anchors.horizontalCenter: parent.horizontalCenter
            Avatar { visible: !card.add; account: card.account; size: 96 }
            Rectangle {
                visible: card.add
                anchors.fill: parent
                radius: width / 2
                color: Theme.raised
                border.width: card.activeFocus ? 1 : 0
                border.color: Theme.line
                Icon { anchors.centerIn: parent; name: "plus"; size: 26 }
            }
        }
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: card.name
            size: 17
            font.weight: Font.DemiBold
        }
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: card.detail
            size: 12.5
            color: Theme.dim
        }
    }
}
