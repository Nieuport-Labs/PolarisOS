// Settings -> Media servers: they fill "Continue watching" on the home screen.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Media servers")
    Component.onCompleted: {
        Media.listServers()
        Media.poll()
    }

    function state(id) {
        var all = Media.states
        for (var i = 0; i < all.length; ++i)
            if (all[i].id === id)
                return all[i]
        return {}
    }
    function stateText(server) {
        if (!server.signedIn)
            return qsTr("Signed out")
        var s = state(server.id).state || "never"
        return s === "ok" ? qsTr("Connected") : s === "never" ? qsTr("Not loaded yet")
             : s === "offline" ? qsTr("Unreachable") : s === "auth" || s === "signedout" ? qsTr("Sign in again")
             : s === "tls" ? qsTr("Certificate problem") : s === "identity" ? qsTr("Different server") : qsTr("Error")
    }
    function typeName(type) { return type === "emby" ? "Emby" : type === "plex" ? "Plex" : "Jellyfin" }
    function signIn(server) {
        if (server.type === "plex")
            Ui.shell.open("plexlink")
        else
            Ui.shell.open("mediaadd", { serverId: server.id, type: server.type, address: server.url, user: server.user || "" })
    }
    function manage(server) {
        Ui.shell.menu(server.name, [
            { text: qsTr("Refresh now"), icon: "restart", action: function () { Media.refreshAll() } },
            { text: qsTr("Sign in again"), icon: "lock", action: function () { page.signIn(server) } },
            { text: qsTr("Remove the server"), icon: "close", action: function () {
                Ui.shell.confirm(qsTr("Remove the server"), qsTr("Forget %1 and its sign-in?").arg(server.name), qsTr("Remove"),
                                 function () { Media.remove(page, server.id, function () {}) })
            } }
        ])
    }

    Notice { visible: !Media.installed; warning: true; text: qsTr("The program %1 is not available on this system.").arg("polaris-media") }
    Notice {
        text: qsTr("Unfinished films and series from your Jellyfin, Emby or Plex server appear on the home screen. Each account has its own servers.")
    }
    Repeater {
        model: Media.servers
        ActionRow {
            required property var modelData
            navId: "media:server:" + modelData.id
            icon: "server"
            label: modelData.name
            description: page.typeName(modelData.type) + " · " + modelData.url
                         + (modelData.secure === false ? " · " + qsTr("not encrypted") : "")
                         + (page.state(modelData.id).error ? "\n" + page.state(modelData.id).error : "")
            value: page.stateText(modelData)
            onActivated: page.manage(modelData)
        }
    }
    ActionRow {
        navId: "media:add"
        visible: Media.installed
        icon: "plus"
        label: qsTr("Add a server")
        onActivated: Ui.shell.open("mediaadd")
    }
    ActionRow {
        navId: "media:refresh"
        visible: Media.servers.length > 0
        icon: "restart"
        label: qsTr("Refresh the lists")
        value: Media.refreshing ? qsTr("Working…") : ""
        chevron: false
        onActivated: Media.refreshAll()
    }
}
