// Which desktop environment the next sign-in starts.
import QtQuick

NavScope {
    id: screen
    anchors.fill: parent
    opaque: true
    property string current: "polaris"
    readonly property var sessions: Accounts.sessions
    defaultItem: {
        var count = list.count
        for (var i = 0; i < count; ++i) {
            var item = list.itemAt(i)
            if (item && item.modelData.id === current)
                return item
        }
        return cancel
    }
    Component.onCompleted: Accounts.refreshSessions()

    GreeterBackground { anchors.fill: parent }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    TvFlick {
        id: flick
        anchors { fill: parent; topMargin: Theme.px(16); bottomMargin: Theme.px(16) }
        contentWidth: width
        contentHeight: Math.max(height, column.height + Theme.px(20))
        revealAbove: Theme.px(90)
        Column {
            id: column
            width: Math.min(Theme.px(560), flick.width - Theme.px(80))
            x: (flick.width - width) / 2
            y: Math.max(Theme.px(10), (flick.height - height) / 2)
            spacing: Theme.px(8)
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: qsTr("Choose an environment")
                display: true
                size: 32
                font.weight: Font.DemiBold
                bottomPadding: Theme.px(14)
            }
            Repeater {
                id: list
                model: screen.sessions
                ActionRow {
                    required property var modelData
                    navId: "session:" + modelData.id
                    navEnabled: modelData.supported
                    label: modelData.name
                    description: modelData.supported ? modelData.comment || "" : qsTr("PolarisOS cannot start X11 environments.")
                    icon: screen.current === modelData.id ? "check" : "display"
                    chevron: false
                    onActivated: {
                        Ui.shell.sessionChoice = modelData.id
                        screen.closeRequested()
                    }
                }
            }
            Notice { text: qsTr("Picture overscan works only in PolarisOS.") }
            Pill {
                id: cancel
                navId: "session:cancel"
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("Back")
                onActivated: screen.closeRequested()
            }
        }
    }
}
