// All installed applications.
import QtQuick

Page {
    id: page
    property string category: ""         // "games" shows that category only
    title: category === "games" ? qsTr("Games") : qsTr("Apps")
    defaultItem: {
        var items = page.items()
        return items.length > 1 ? items[1] : null
    }

    CategoryGrid {
        id: grid
        anchors.fill: parent
        apps: Catalog.grouped(Catalog.all).filter(function (a) {
            return (a.installed || a.custom) && (page.category === "" || a.category === page.category)
        })
        onPicked: function (app) { Ui.shell.launch(app) }
        onOptions: function (app) { Ui.shell.appMenu(app, false) }
    }
    Label {
        visible: grid.groups.length === 0
        anchors.centerIn: parent
        width: Math.min(implicitWidth, parent.width - page.side * 2)
        text: Catalog.error !== "" ? Catalog.error : qsTr("No applications yet.")
        color: Theme.dim
    }
}
