// One application: open it, manage the home screen, install or remove it.
import QtQuick

Dialog {
    id: dialog
    property string appId
    property var app: ({})
    readonly property bool busy: Catalog.busy.indexOf(appId) >= 0
    property bool onHome: false
    cardWidth: 480
    readonly property bool needsUrl: app.needsSetup === true
    defaultItem: needsUrl ? urlButton : openButton.visible ? openButton : installButton.visible ? installButton : homeButton

    function update() {
        var next = Catalog.app(appId)
        if (!next.id) {
            if (app.id)
                Qt.callLater(function () { Ui.shell.close(dialog) })
            return
        }
        app = next
        onHome = Catalog.isOnHome(appId)
    }
    Component.onCompleted: update()
    Connections {
        target: Catalog
        function onAppsChanged() { dialog.update() }
        function onHomeChanged() { dialog.update() }
    }

    Row {
        spacing: Theme.px(16)
        Rectangle {
            width: Theme.px(130)
            height: Theme.px(74)
            radius: Theme.px(12)
            color: dialog.app.color || "#2a2f3b"
            border.width: 1
            border.color: Qt.rgba(1, 1, 1, 0.14)
            Text {
                anchors { fill: parent; margins: Theme.px(8) }
                text: dialog.app.name || ""
                textFormat: Text.PlainText
                color: dialog.app.textColor || "#ffffff"
                font.family: Theme.displayFont
                font.weight: Font.Bold
                font.pixelSize: Theme.px(18)
                minimumPixelSize: Theme.px(9)
                fontSizeMode: Text.Fit
                wrapMode: Text.WordWrap
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
            }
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
                text: dialog.busy ? qsTr("Working…") : !dialog.app.installed ? qsTr("Not installed")
                     : dialog.app.web && dialog.app.web.url ? dialog.app.web.url : qsTr("Installed")
            }
        }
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
        radius: Theme.px(12)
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
        radius: Theme.px(12)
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
        radius: Theme.px(12)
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
        radius: Theme.px(12)
        icon: dialog.onHome ? "mute" : "plus"
        text: dialog.onHome ? qsTr("Remove from home screen") : qsTr("Add to home screen")
        onActivated: {
            if (dialog.onHome)
                Ui.shell.removeFromHome(dialog.appId)
            else
                Catalog.addToHome(dialog.appId)
        }
    }
    Pill {
        navId: "detail:uninstall"
        visible: dialog.app.kind === "flatpak" && dialog.app.installed === true
        navEnabled: !dialog.busy
        width: parent.width
        radius: Theme.px(12)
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
        radius: Theme.px(12)
        text: qsTr("Delete this application")
        onActivated: {
            var id = dialog.appId
            Ui.shell.confirm(qsTr("Delete this application"), qsTr("Delete %1?").arg(dialog.app.name), qsTr("Delete"),
                             function () { Catalog.remove(id) })
        }
    }
    Pill { navId: "detail:close"; width: parent.width; radius: Theme.px(12); flat: true; text: qsTr("Close"); onActivated: dialog.closeRequested() }
}
