// Full screen page with a title bar; content goes below it and above the footer.
import QtQuick

NavScope {
    id: page
    anchors.fill: parent
    opaque: true
    property string title
    property string icon
    property var backAction: null        // what "Back" does instead of closing
    property alias actions: actionRow.data
    default property alias content: body.data
    readonly property real side: Theme.px(40)

    Rectangle { anchors.fill: parent; color: Qt.rgba(0.035, 0.043, 0.07, 0.93) }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    Row {
        x: page.side
        y: Theme.px(20)
        height: Theme.px(44)
        spacing: Theme.px(14)
        Icon { name: page.icon; size: 28; anchors.verticalCenter: parent.verticalCenter }
        Label { text: page.title; display: true; size: 30; font.weight: Font.DemiBold; height: parent.height }
    }
    Row {
        anchors { right: parent.right; rightMargin: page.side; top: parent.top; topMargin: Theme.px(22) }
        spacing: Theme.px(10)
        Row { id: actionRow; spacing: Theme.px(10) }
        Pill { navId: "page:back"; text: qsTr("Back"); onActivated: page.backAction ? page.backAction() : page.closeRequested() }
    }
    Item {
        id: body
        anchors { fill: parent; topMargin: Theme.px(80); bottomMargin: Theme.footer }
    }
}
