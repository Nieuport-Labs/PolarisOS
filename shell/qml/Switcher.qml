// Running applications: switch to one or close it.
import QtQuick

Page {
    id: page
    title: qsTr("Running apps")
    icon: "windows"
    readonly property var windows: Ui.shell ? Ui.shell.openWindows : []
    defaultItem: {
        var count = cards.count
        return count ? cards.itemAt(0).card : null
    }

    TvFlick {
        id: flick
        anchors.fill: parent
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
        anchors.centerIn: parent
        width: Math.min(implicitWidth, parent.width - page.side * 2)
        wrapMode: Text.WordWrap
        horizontalAlignment: Text.AlignHCenter
        color: Theme.dim
        text: Comp.connected ? qsTr("No applications are running.")
                             : qsTr("Switching applications needs the Polaris compositor, which is not running.")
    }
}
