// Add a media server, or sign in to one again. The password stays in memory until it is
// handed to polaris-media on its standard input.
import QtQuick

Dialog {
    id: dialog
    property string serverId: ""
    property string type: "jellyfin"
    property string address: ""
    property string user: ""
    property string password: ""
    property string problem: ""
    property bool busy: false
    property bool added: false           // added here and not signed in yet
    readonly property bool again: serverId !== "" && !added
    readonly property bool plex: type === "plex"
    title: again ? qsTr("Sign in again") : qsTr("Add a server")
    cardWidth: 660
    defaultItem: plex ? plexRow : again ? passwordRow : addressRow
    Component.onDestruction: if (added) Media.remove(Ui.shell, serverId, function () {})

    function normalised(text) {
        var t = text.trim()
        if (t === "")
            return ""
        // servers at home usually speak plain HTTP on a port of their own
        if (t.indexOf("://") < 0)
            t = (/^(\d{1,3}\.){3}\d{1,3}|:\d+|\.local($|\/|:)/.test(t) ? "http://" : "https://") + t
        return Catalog.checkUrl(t)
    }
    function forgetAdded() {
        if (added) {
            Media.remove(Ui.shell, serverId, function () {})
            added = false
            serverId = ""
        }
    }
    function signIn() {
        Media.login(dialog, serverId, user, password, function (reply) {
            dialog.busy = false
            if (!reply.ok) {
                dialog.problem = reply.text
                return
            }
            dialog.added = false
            Ui.shell.toast(qsTr("Signed in."), false)
            dialog.closeRequested()
        })
    }
    function connectServer() {
        if (busy)
            return
        if (!again && normalised(address) === "") {
            problem = qsTr("Enter a valid web address.")
            return
        }
        if (user === "") {
            problem = qsTr("Enter the user name.")
            return
        }
        busy = true
        problem = ""
        if (serverId !== "") {
            signIn()
            return
        }
        Media.add(dialog, type, normalised(address), function (reply) {
            if (!reply.ok) {
                dialog.busy = false
                dialog.problem = reply.text
                return
            }
            dialog.serverId = reply.id
            dialog.added = true
            dialog.signIn()
        })
    }

    ChoiceRow {
        navId: "mediaadd:type"
        visible: !dialog.again
        enabledChoice: !dialog.busy
        label: qsTr("Server")
        options: [{ value: "jellyfin", label: "Jellyfin" }, { value: "emby", label: "Emby" }, { value: "plex", label: "Plex" }]
        current: dialog.type
        onChosen: function (v) {
            dialog.forgetAdded()
            dialog.type = v
            dialog.problem = ""
        }
    }
    ActionRow {
        id: addressRow
        navId: "mediaadd:url"
        visible: !dialog.plex && !dialog.again
        label: qsTr("Server address")
        value: dialog.address !== "" ? dialog.address : qsTr("enter")
        onActivated: Ui.shell.input(qsTr("Server address"), dialog.address, {}, function (v) {
            if (v.trim() !== dialog.address) {
                dialog.forgetAdded()
                dialog.address = v.trim()
            }
            dialog.problem = ""
        })
    }
    ActionRow {
        navId: "mediaadd:user"
        visible: !dialog.plex
        label: qsTr("User name")
        value: dialog.user !== "" ? dialog.user : qsTr("enter")
        onActivated: Ui.shell.input(qsTr("User name"), dialog.user, {}, function (v) { dialog.user = v.trim(); dialog.problem = "" })
    }
    ActionRow {
        id: passwordRow
        navId: "mediaadd:password"
        visible: !dialog.plex
        label: qsTr("Password")
        value: dialog.password !== "" ? "••••••" : qsTr("enter")
        onActivated: Ui.shell.input(qsTr("Password"), dialog.password, { password: true }, function (v) { dialog.password = v; dialog.problem = "" })
    }
    Notice {
        visible: !dialog.plex && dialog.normalised(dialog.address).indexOf("http://") === 0
        warning: true
        text: qsTr("This address is not encrypted: the password travels over the network readable.")
    }
    ActionRow {
        id: plexRow
        navId: "mediaadd:plex"
        visible: dialog.plex
        icon: "phone"
        label: qsTr("Sign in with a code at plex.tv")
        description: qsTr("You confirm a short code on your phone; no password is typed here.")
        onActivated: {
            var shell = Ui.shell
            shell.close(dialog)
            shell.open("plexlink")
        }
    }
    Notice { visible: dialog.problem !== ""; warning: true; text: dialog.problem }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(12)
        Pill { navId: "mediaadd:cancel"; text: qsTr("Cancel"); onActivated: dialog.closeRequested() }
        Pill {
            navId: "mediaadd:connect"
            visible: !dialog.plex
            primary: true
            text: dialog.busy ? qsTr("Connecting…") : qsTr("Connect")
            onActivated: dialog.connectServer()
        }
    }
}
