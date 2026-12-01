// Full screen page: back button and title on top, content below.
import QtQuick

NavScope {
    id: page
    anchors.fill: parent
    opaque: true
    property string title
    property var backAction: null        // what "Back" does instead of closing
    property alias actions: actionRow.data
    property alias backButton: back
    default property alias content: body.data
    readonly property real side: Theme.px(56)

    Rectangle { anchors.fill: parent; color: Theme.night }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    Pill {
        id: back
        x: page.side
        y: Theme.px(26)
        width: Theme.px(44)
        height: width
        pad: 0
        iconSize: 22
        icon: "chevron-left"
        navId: "page:back"
        Accessible.name: qsTr("Back")
        onActivated: page.backAction ? page.backAction() : page.closeRequested()
    }
    Label {
        anchors { left: back.right; leftMargin: Theme.px(18); right: actionRow.left; rightMargin: Theme.px(16); verticalCenter: back.verticalCenter }
        text: page.title
        display: true
        size: 26
        font.weight: Font.DemiBold
    }
    Row {
        id: actionRow
        anchors { right: parent.right; rightMargin: page.side; verticalCenter: back.verticalCenter }
        spacing: Theme.px(10)
    }
    Item {
        id: body
        anchors { fill: parent; topMargin: Theme.px(92); bottomMargin: Theme.footer }
    }
}
