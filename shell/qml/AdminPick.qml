// "Who confirms this?": the administrators of the device.
import QtQuick

NavScope {
    id: screen
    anchors.fill: parent
    opaque: true
    property var chosen: null            // function(account)
    readonly property var admins: Accounts.list.filter(function (a) { return a.admin })
    defaultItem: {
        var count = people.count
        return count ? people.itemAt(0) : cancel
    }

    GreeterBackground { anchors.fill: parent }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    Column {
        anchors.centerIn: parent
        width: parent.width
        spacing: Theme.px(24)
        Label {
            width: parent.width - Theme.px(80)
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("Confirm with an administrator")
            display: true
            size: 30
            font.weight: Font.DemiBold
        }
        TvFlick {
            width: Math.min(parent.width, row.width)
            height: row.height
            anchors.horizontalCenter: parent.horizontalCenter
            contentWidth: row.width
            contentHeight: height
            Row {
                id: row
                padding: Theme.px(14)
                spacing: Theme.px(24)
                Repeater {
                    id: people
                    model: screen.admins
                    PersonCard {
                        required property var modelData
                        account: modelData
                        navId: "admin:" + modelData.id
                        detail: modelData.has_pin ? qsTr("PIN protected") : qsTr("No PIN")
                        onActivated: if (screen.chosen) screen.chosen(modelData)
                    }
                }
            }
        }
        Pill {
            id: cancel
            navId: "admin:cancel"
            anchors.horizontalCenter: parent.horizontalCenter
            text: qsTr("Cancel")
            onActivated: screen.closeRequested()
        }
    }
}
