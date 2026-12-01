// One application: open it, manage the home screen, install or remove it.
import QtQuick

Dialog {
    id: dialog
    property string appId
    property var app: ({})
    readonly property bool busy: Catalog.busy.indexOf(appId) >= 0
    property bool onHome: false
    property var others: []
    readonly property int percent: Catalog.progress[appId] === undefined ? -1 : Catalog.progress[appId]
    cardWidth: 480
    readonly property bool needsUrl: app.needsSetup === true
    defaultItem: needsUrl ? urlButton : openButton.visible ? openButton : installButton.visible ? installButton : homeButton

    function showVariant(id) {
        appId = id
        update()
        focusDefault()
    }
    function update() {
        var next = Catalog.app(appId)
        if (!next.id) {
            if (app.id)
                Qt.callLater(function () { Ui.shell.close(dialog) })
            return
        }
        app = next
        onHome = Catalog.isOnHome(appId)
        others = Catalog.variants(appId)
    }
    Component.onCompleted: update()
    Connections {
        target: Catalog
        function onAppsChanged() { dialog.update() }
        function onHomeChanged() { dialog.update() }
    }

    Row {
        spacing: Theme.px(16)
        AppTile {
            width: Theme.px(132)
            height: Theme.px(74)
            radius: Theme.px(16)
            navEnabled: false
            opacity: 1
            app: dialog.app.id ? Object.assign({}, dialog.app, { installed: true }) : ({})
        }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            width: dialog.width > 0 ? Math.max(Theme.px(100), Math.min(Theme.px(480), dialog.width - Theme.px(40)) - Theme.px(200)) : 0
            spacing: Theme.px(3)
            Label { width: parent.width; text: dialog.app.name || ""; display: true; size: 22; font.weight: Font.DemiBold }
            Label {
                width: parent.width
                size: 13
                color: Theme.dim
                text: {
                    var a = dialog.app
                    if (a.kind === "flatpak")
                        return qsTr("Flatpak application")
                    if (a.kind === "native")
                        return qsTr("System application")
                    return qsTr("Web application")
                }
            }
            Label {
                width: parent.width
                size: 13
                color: Theme.dim
                text: dialog.busy ? (dialog.percent < 0 ? qsTr("Working…") : qsTr("Installing %1 %").arg(dialog.percent))
                     : !dialog.app.installed ? qsTr("Not installed")
                     : dialog.app.web && dialog.app.web.url ? dialog.app.web.url : qsTr("Installed")
            }
        }
    }
    Busy {
        visible: dialog.busy
        width: parent.width
        percent: dialog.percent
    }
    Label {
        visible: dialog.app.kind === "native" && !dialog.app.installed
        width: parent.width
        wrapMode: Text.WordWrap
        size: 13
        color: Theme.warn
        text: qsTr("Install the system package %1 to use this application.")
              .arg(dialog.app.native && dialog.app.native.package ? dialog.app.native.package : "")
    }
    Pill {
        id: openButton
        navId: "detail:open"
        visible: dialog.app.installed === true && !dialog.needsUrl
        width: parent.width
        radius: Theme.px(16)
        primary: true
        text: qsTr("Open")
        onActivated: {
            var a = dialog.app
            Ui.shell.close(dialog)
            Ui.shell.launch(a)
        }
    }
    Pill {
        id: urlButton
        navId: "detail:url"
        visible: dialog.app.web !== undefined && dialog.app.web.configurableUrl === true
        navEnabled: !dialog.busy
        width: parent.width
        radius: Theme.px(16)
        primary: dialog.needsUrl
        text: dialog.needsUrl ? qsTr("Set server address") : qsTr("Change server address")
        onActivated: {
            var id = dialog.appId
            Ui.shell.input(qsTr("Server address"), dialog.app.web.url, {},
                           function (v) { Catalog.setServerUrl(id, v) })
        }
    }
    Pill {
        id: installButton
        navId: "detail:install"
        visible: dialog.app.kind === "flatpak" && dialog.app.installed === false
        navEnabled: !dialog.busy
        width: parent.width
        radius: Theme.px(16)
        primary: true
        text: dialog.busy ? qsTr("Installing…") : qsTr("Install")
        onActivated: {
            Catalog.install(dialog.appId)
            Ui.shell.toast(qsTr("Installing %1. This can take a few minutes.").arg(dialog.app.name), false)
        }
    }
    Pill {
        id: homeButton
        navId: "detail:home"
        width: parent.width
        radius: Theme.px(16)
        icon: dialog.onHome ? "mute" : "plus"
        text: dialog.onHome ? qsTr("Remove from home screen") : qsTr("Add to home screen")
        onActivated: {
            if (dialog.onHome)
                Ui.shell.removeFromHome(dialog.appId)
            else
                Catalog.addToHome(dialog.appId)
        }
    }
    Repeater {
        model: dialog.others
        Pill {
            required property var modelData
            navId: "detail:variant:" + modelData.id
            width: parent ? parent.width : 0
            radius: Theme.px(16)
            icon: "apps"
            text: modelData.kind === "web" ? qsTr("Web version")
                  : modelData.installed ? qsTr("Installed application") : qsTr("Application to install")
            // later: changing the application removes this button
            onActivated: Qt.callLater(dialog.showVariant, modelData.id)
        }
    }
    Pill {
        navId: "detail:uninstall"
        visible: dialog.app.kind === "flatpak" && dialog.app.installed === true
        navEnabled: !dialog.busy
        width: parent.width
        radius: Theme.px(16)
        text: qsTr("Uninstall")
        onActivated: {
            var id = dialog.appId
            Ui.shell.confirm(qsTr("Uninstall"), qsTr("Uninstall %1?").arg(dialog.app.name), qsTr("Uninstall"),
                             function () { Catalog.uninstall(id) })
        }
    }
    Pill {
        navId: "detail:remove"
        visible: dialog.app.custom === true
        width: parent.width
        radius: Theme.px(16)
        text: qsTr("Delete this application")
        onActivated: {
            var id = dialog.appId
            Ui.shell.confirm(qsTr("Delete this application"), qsTr("Delete %1?").arg(dialog.app.name), qsTr("Delete"),
                             function () { Catalog.remove(id) })
        }
    }
    Pill { navId: "detail:close"; width: parent.width; radius: Theme.px(16); flat: true; text: qsTr("Close"); onActivated: dialog.closeRequested() }
}
