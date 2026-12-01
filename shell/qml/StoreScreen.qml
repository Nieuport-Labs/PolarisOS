// The TV Store: the whole catalog by category.
import QtQuick

Page {
    id: page
    title: qsTr("Store")
    property string category: "all"
    readonly property var categories: [
        { id: "all", name: qsTr("All") }, { id: "video", name: qsTr("Video") }, { id: "music", name: qsTr("Music") },
        { id: "games", name: qsTr("Games") }, { id: "tools", name: qsTr("Tools") }, { id: "custom", name: qsTr("My own") }
    ]
    readonly property var shown: Catalog.grouped(Catalog.all).filter(function (a) {
        return page.category === "all" || (page.category === "custom" ? a.custom || a.category === "custom" : a.category === page.category)
    })
    defaultItem: {
        var count = tabs.count
        return count ? tabs.itemAt(0) : null
    }

    actions: [
        Pill { navId: "store:add"; icon: "plus"; text: qsTr("Add your own"); primary: true; onActivated: Ui.shell.open("addapp") },
        Pill { navId: "store:bazaar"; icon: "store"; text: qsTr("Open Bazaar"); onActivated: Catalog.openBazaar() }
    ]

    Row {
        id: tabRow
        x: page.side
        y: Theme.px(4)
        spacing: Theme.px(8)
        Repeater {
            id: tabs
            model: page.categories
            Pill {
                required property var modelData
                navId: "tab:" + modelData.id
                text: modelData.name
                textSize: 14
                flat: true
                selectedFill: Theme.raised
                selected: page.category === modelData.id
                onActivated: {
                    page.category = modelData.id
                    grid.settle()
                    grid.contentY = 0
                }
            }
        }
    }
    CategoryGrid {
        id: grid
        anchors { fill: parent; topMargin: Theme.px(58) }
        apps: page.shown
        showStatus: true
        onPicked: function (app) { Ui.shell.open("details", { appId: app.id }) }
        onOptions: function (app) { Ui.shell.appMenu(app, false) }
    }
    Label {
        visible: page.shown.length === 0
        anchors.centerIn: parent
        width: Math.min(implicitWidth, parent.width - page.side * 2)
        text: Catalog.error !== "" && Catalog.all.length === 0 ? Catalog.error
             : page.category === "custom" ? qsTr("Add any website as an application with “Add your own”.")
             : qsTr("Nothing here yet.")
        color: Theme.dim
    }
}
