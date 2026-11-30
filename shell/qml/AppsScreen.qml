// All installed applications.
import QtQuick

Page {
    id: page
    title: qsTr("Apps")
    icon: "apps"
    defaultItem: {
        var items = page.items()
        return items.length > 1 ? items[1] : null
    }

    CategoryGrid {
        anchors.fill: parent
        apps: Catalog.all.filter(function (a) { return a.installed || a.custom })
        onPicked: function (app) { Ui.shell.launch(app) }
        onOptions: function (app) { Ui.shell.appMenu(app, false) }
    }
    Label {
        visible: Catalog.all.length === 0
        anchors.centerIn: parent
        width: Math.min(implicitWidth, parent.width - page.side * 2)
        text: Catalog.error !== "" ? Catalog.error : qsTr("No applications yet.")
        color: Theme.dim
    }
}
