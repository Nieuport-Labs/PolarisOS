// Overview of the running applications: switch to one or close it, go home, open
// the keyboard. Reached from the hot corner (so it works with the mouse alone) and
// with the Windows or Menu key.
import QtQuick

NavScope {
    id: page
    anchors.fill: parent
    opaque: true
    property bool fromApp: false         // opened over an application: "back" returns to it
    readonly property var windows: Ui.shell ? Ui.shell.openWindows : []
    readonly property bool returns: fromApp && Comp.lastApp > 0
    backHandler: function () {
        if (!returns)
            return false
        Ui.shell.backToApp()
        return true
    }
    // the card of the application used last
    defaultItem: {
        var count = cards.count
        for (var i = 0; i < count; ++i) {
            var cell = cards.itemAt(i)
            if (cell && cell.modelData.id === Comp.lastApp)
                return cell.card
        }
        return count && cards.itemAt(0) ? cards.itemAt(0).card : homeButton
    }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0.031, 0.035, 0.043, 0.975) }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    readonly property real gap: Theme.px(28)
    readonly property real room: height - bar.height - gap - Theme.px(32)

    TvFlick {
        id: flick
        x: 0
        y: Math.max(Theme.px(16), Math.round((page.height - height - page.gap - bar.height) / 2))
        width: parent.width
        height: Math.min(column.height, page.room)
        contentWidth: width
        contentHeight: column.height
        revealAbove: Theme.px(60)
        Column {
            id: column
            width: flick.width
            spacing: Theme.px(18)
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: qsTr("Running apps")
                display: true
                size: 30
                font.weight: Font.DemiBold
            }
            Flow {
                id: flow
                readonly property real card: Theme.px(230)
                readonly property real space: Theme.px(22)
                readonly property int columns: Math.max(1, Math.min(page.windows.length,
                    Math.floor((Math.min(column.width - Theme.px(60), Theme.px(1100)) + space) / (card + space))))
                visible: page.windows.length > 0
                anchors.horizontalCenter: parent.horizontalCenter
                width: columns * card + (columns - 1) * space + Theme.px(24)
                leftPadding: Theme.px(12)
                topPadding: Theme.px(12)
                bottomPadding: Theme.px(12)
                spacing: space
                Repeater {
                    id: cards
                    model: page.windows
                    Column {
                        id: cell
                        required property var modelData
                        property alias card: tile
                        readonly property var app: {
                            var found = Catalog.appForWindow(modelData.app_id || "", modelData.title || "")
                            return found.id ? found : { id: "", name: modelData.title || modelData.app_id || "?",
                                                        color: "#2a2f3b", textColor: "#ffffff" }
                        }
                        spacing: Theme.px(14)
                        AppTile {
                            id: tile
                            app: cell.app
                            navId: "window:" + cell.modelData.id
                            width: flow.card
                            height: Theme.px(130)
                            radius: Theme.px(24)
                            holdable: false
                            Accessible.name: cell.modelData.title || ""
                            onActivated: {
                                var id = cell.modelData.id
                                Ui.shell.close(page)
                                Comp.activate(id)
                            }
                        }
                        Pill {
                            navId: "close:" + cell.modelData.id
                            width: flow.card
                            height: Theme.px(38)
                            radius: Theme.px(16)
                            textSize: 13.5
                            text: qsTr("Close")
                            onActivated: Comp.closeWindow(cell.modelData.id)
                        }
                    }
                }
            }
            Label {
                visible: page.windows.length === 0
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.min(Math.ceil(implicitWidth), parent.width - Theme.px(112))
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
                color: Theme.dim
                text: Comp.connected ? qsTr("No applications are running.")
                                     : qsTr("Switching applications needs the Polaris compositor, which is not running.")
            }
        }
    }
    Row {
        id: bar
        anchors.horizontalCenter: parent.horizontalCenter
        y: flick.y + flick.height + page.gap
        height: Theme.px(48)
        spacing: Theme.px(18)
        Pill {
            id: homeButton
            navId: "overview:home"; icon: "home"; text: qsTr("Home")
            height: Theme.px(48); radius: Theme.px(16); pad: 28
            onActivated: Ui.shell.goHome()
        }
        Pill {
            navId: "overview:keyboard"; icon: "keyboard"; text: qsTr("Keyboard")
            height: Theme.px(48); radius: Theme.px(16); pad: 28
            visible: Comp.lastApp > 0
            onActivated: Ui.shell.openKeyboard()
        }
        Pill {
            navId: "overview:quick"; icon: "settings"; text: qsTr("Quick settings")
            height: Theme.px(48); radius: Theme.px(16); pad: 28
            onActivated: Ui.shell.open("quick")
        }
        Pill {
            navId: "overview:back"; text: page.returns ? qsTr("Back to app") : qsTr("Back")
            height: Theme.px(48); radius: Theme.px(16); pad: 28
            onActivated: page.returns ? Ui.shell.backToApp() : page.closeRequested()
        }
    }
}
