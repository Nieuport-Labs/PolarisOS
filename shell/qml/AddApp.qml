// "Add your own": any website as an application.
import QtQuick

Dialog {
    id: dialog
    property string appName: ""
    property string url: ""
    property string tileColor: "#1d4ed8"
    property string problem: ""
    title: qsTr("Add your own application")
    cardWidth: 560
    defaultItem: nameRow

    ActionRow {
        id: nameRow
        navId: "add:name"
        label: qsTr("Name")
        value: dialog.appName !== "" ? dialog.appName : qsTr("enter")
        onActivated: Ui.shell.input(qsTr("Name"), dialog.appName, {}, function (v) { dialog.appName = v.trim(); dialog.problem = "" })
    }
    ActionRow {
        navId: "add:url"
        label: qsTr("Web address")
        value: dialog.url !== "" ? dialog.url : qsTr("enter")
        onActivated: Ui.shell.input(qsTr("Web address"), dialog.url, {}, function (v) { dialog.url = v.trim(); dialog.problem = "" })
    }
    SwatchRow {
        navId: "add:color"
        label: qsTr("Tile colour")
        colors: ["#1d4ed8", "#0f766e", "#b45309", "#be123c", "#6d28d9", "#374151"]
        current: dialog.tileColor
        onChosen: function (c) { dialog.tileColor = c }
    }
    Label {
        visible: dialog.problem !== ""
        width: parent.width
        text: dialog.problem
        color: Theme.warn
        wrapMode: Text.WordWrap
        size: 14
    }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(12)
        Pill { navId: "add:cancel"; text: qsTr("Cancel"); onActivated: dialog.closeRequested() }
        Pill {
            navId: "add:save"
            primary: true
            text: qsTr("Add")
            onActivated: {
                if (dialog.appName === "" || Catalog.checkUrl(dialog.url) === "") {
                    dialog.problem = qsTr("Enter a name and a valid web address.")
                    return
                }
                Ui.shell.knownBeforeAdd = Catalog.all.map(function (a) { return a.id })
                Catalog.addCustom(dialog.appName, dialog.url, dialog.tileColor)
                dialog.closeRequested()
            }
        }
    }
}
