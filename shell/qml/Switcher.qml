// Overview of the running applications: switch to one or close it, go home, open
// the keyboard. Reached from the hot corner, so it works with the mouse alone.
import QtQuick

Page {
    id: page
    title: qsTr("Running apps")
    icon: "windows"
    property bool fromApp: false         // opened over an application: "back" returns to it
    readonly property var windows: Ui.shell ? Ui.shell.openWindows : []
    backAction: fromApp && Comp.lastApp ? function () { Ui.shell.backToApp() } : null
    backHandler: function () {
        if (!backAction)
            return false
        backAction()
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
        return count && cards.itemAt(0) ? cards.itemAt(0).card : null
    }

    TvFlick {
        id: flick
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: bar.top }
        contentWidth: width
        contentHeight: flow.height + Theme.px(30)
        Flow {
            id: flow
            x: page.side
            y: Theme.px(18)
            width: flick.width - page.side * 2
            spacing: Theme.px(26)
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
                    spacing: Theme.px(10)
                    RecentCard {
                        id: tile
                        app: cell.app
                        navId: "window:" + cell.modelData.id
                        width: Theme.px(272)
                        height: Theme.px(154)
                        holdable: false
                        onActivated: {
                            var id = cell.modelData.id
                            Ui.shell.close(page)
                            Comp.activate(id)
                        }
                    }
                    Label {
                        width: tile.width
                        horizontalAlignment: Text.AlignHCenter
                        text: cell.modelData.title || cell.modelData.app_id || ""
                        size: 12
                        color: Theme.dim
                    }
                    Pill {
                        navId: "close:" + cell.modelData.id
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: qsTr("Close")
                        textSize: 13
                        onActivated: Comp.closeWindow(cell.modelData.id)
                    }
                }
            }
        }
    }
    Label {
        visible: page.windows.length === 0
        anchors.centerIn: flick
        width: Math.min(implicitWidth, parent.width - page.side * 2)
        wrapMode: Text.WordWrap
        horizontalAlignment: Text.AlignHCenter
        color: Theme.dim
        text: Comp.connected ? qsTr("No applications are running.")
                             : qsTr("Switching applications needs the Polaris compositor, which is not running.")
    }
    Row {
        id: bar
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(14) }
        height: Theme.px(52)
        spacing: Theme.px(14)
        Pill {
            navId: "overview:home"; icon: "home"; text: qsTr("Home"); textSize: 16
            anchors.verticalCenter: parent.verticalCenter
            onActivated: Ui.shell.goHome()
        }
        Pill {
            navId: "overview:keyboard"; icon: "keyboard"; text: qsTr("Keyboard"); textSize: 16
            visible: Comp.lastApp > 0
            anchors.verticalCenter: parent.verticalCenter
            onActivated: Ui.shell.openKeyboard()
        }
        Pill {
            navId: "overview:back"; text: qsTr("Back to app"); textSize: 16
            visible: Comp.lastApp > 0
            anchors.verticalCenter: parent.verticalCenter
            onActivated: Ui.shell.backToApp()
        }
    }
}
