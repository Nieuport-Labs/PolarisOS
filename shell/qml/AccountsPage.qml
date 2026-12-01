// Settings -> Accounts. What is offered follows the role of the signed in account;
// the account service checks everything again.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Accounts")
    readonly property var me: Accounts.me
    readonly property bool known: me.id !== undefined
    readonly property bool admin: me.admin === true
    readonly property var others: Accounts.list.filter(function (a) { return a.id !== page.me.id })
    readonly property bool openAdmin: Accounts.list.some(function (a) { return a.admin && !a.has_pin })
    readonly property var tones: ["#2f6fed", "#b0457a", "#2c8a63", "#b46a1f", "#6d4bd1"]
    preferred: known ? nameRow : null
    Component.onCompleted: {
        Accounts.refresh()
        Accounts.refreshSessions()
    }

    function role(a) {
        return a.admin ? qsTr("Administrator") : a.child ? qsTr("Child account") : qsTr("User")
    }
    function send(request, done) {
        var shell = Ui.shell
        Accounts.request(page, request, function (reply) {
            if (!reply.ok)
                shell.toast(reply.text, true)
            else if (done)
                shell.toast(done, false)
        })
    }
    function rename(a) {
        var id = a.id
        Ui.shell.input(qsTr("Your name"), a.name, {}, function (v) {
            if (v.trim() !== "" && v.trim() !== a.name)
                page.send({ op: "rename", id: id, name: v.trim() })
        })
    }
    function choosePicture(a) {
        var id = a.id
        Ui.shell.open("picker", { chosen: function (path) {
            var data = Accounts.encodeAvatar(path)
            if (data === "")
                Ui.shell.toast(qsTr("This picture cannot be read."), true)
            else
                page.send({ op: "set_avatar", id: id, image: data })
        } })
    }
    function pictureMenu(a) {
        var options = [{ text: qsTr("Choose a picture"), icon: "plus", action: function () { page.choosePicture(a) } }]
        if (a.avatar.image !== "")
            options.push({ text: qsTr("Use the initial"), icon: "user",
                           action: function () { page.send({ op: "set_avatar", id: a.id, image: null }) } })
        Ui.shell.menu(qsTr("Profile picture"), options)
    }
    // the current PIN is needed to change or remove one's own
    function withCurrentPin(then) {
        var shell = Ui.shell
        var pad = shell.open("pin", { account: page.me, heading: qsTr("Current PIN"), digits: page.me.pin_length })
        if (page.me.locked_for > 0)
            pad.lock(page.me.locked_for)
        pad.submit = function (pin) {
            shell.close(pad)
            then(pin)
        }
    }
    function newPin(a, current) {
        Ui.shell.askNewPin(a, function (pin) {
            var request = { op: "set_pin", id: a.id, pin: pin }
            if (current !== undefined)
                request.current_pin = current
            page.send(request, qsTr("The PIN has been set."))
        })
    }
    function ownPin() {
        if (!me.has_pin) {
            newPin(me)
            return
        }
        var id = me.id
        Ui.shell.menu("PIN", [
            { text: qsTr("Change the PIN"), icon: "lock", action: function () {
                page.withCurrentPin(function (current) { page.newPin(page.me, current) }) } },
            { text: qsTr("Remove the PIN"), icon: "mute", action: function () {
                page.withCurrentPin(function (current) {
                    page.send({ op: "set_pin", id: id, pin: null, current_pin: current }, qsTr("The PIN has been removed."))
                }) } }
        ])
    }
    function sessionName(id) {
        var all = Accounts.sessions
        for (var i = 0; i < all.length; ++i)
            if (all[i].id === id)
                return all[i].name
        return "PolarisOS"
    }
    function sessionMenu() {
        var id = me.id
        var options = Accounts.sessions.filter(function (s) { return s.supported }).map(function (s) {
            return { text: s.name, icon: s.id === page.me.session ? "check" : "display",
                     action: function () { page.send({ op: "set_session", id: id, session: s.id }) } }
        })
        if (options.length)
            Ui.shell.menu(qsTr("Environment after signing in"), options)
    }
    function setAutologin(a, on) {
        page.send({ op: "set_autologin", id: on ? a.id : null },
                  on ? qsTr("Applies after the next start.") : "")
    }
    function remove(a) {
        function ask(deleteHome) {
            Ui.shell.confirm(qsTr("Delete the account"),
                             deleteHome ? qsTr("Delete %1 with all files? This cannot be undone.").arg(a.name)
                                        : qsTr("Delete %1 and keep the files aside? Only the system administrator can restore them.").arg(a.name),
                             qsTr("Delete"),
                             function () { page.send({ op: "delete", id: a.id, delete_home: deleteHome }, qsTr("The account has been deleted.")) })
        }
        Ui.shell.menu(qsTr("Delete the account"), [
            { text: qsTr("Delete and keep the files"), icon: "user", action: function () { ask(false) } },
            { text: qsTr("Delete with all files"), icon: "mute", action: function () { ask(true) } }
        ])
    }
    function manage(a) {
        var options = [
            { text: qsTr("Rename"), icon: "user", action: function () { page.rename(a) } },
            { text: qsTr("Profile picture"), icon: "palette", action: function () { page.pictureMenu(a) } },
            { text: a.has_pin ? qsTr("Change the PIN") : qsTr("Set a PIN"), icon: "lock",
              action: function () { page.newPin(a) } }
        ]
        if (a.has_pin)
            options.push({ text: qsTr("Remove the PIN"), icon: "mute",
                           action: function () { page.send({ op: "set_pin", id: a.id, pin: null }, qsTr("The PIN has been removed.")) } })
        if (a.locked_for > 0)
            options.push({ text: qsTr("Unlock"), icon: "check", action: function () { page.send({ op: "unlock", id: a.id }) } })
        var roles = [{ admin: true, child: false, text: qsTr("Make an administrator") },
                     { admin: false, child: false, text: qsTr("Make a regular user") },
                     { admin: false, child: true, text: qsTr("Make a child account") }]
        roles.forEach(function (r) {
            if (r.admin !== a.admin || r.child !== a.child)
                options.push({ text: r.text, icon: "shield",
                               action: function () { page.send({ op: "set_role", id: a.id, admin: r.admin, child: r.child }) } })
        })
        var auto = Accounts.autologin === a.id
        options.push({ text: auto ? qsTr("Ask who is watching after the start") : qsTr("Sign in automatically after the start"),
                       icon: "power", action: function () { page.setAutologin(a, !auto) } })
        options.push({ text: qsTr("Delete the account"), icon: "close", action: function () { page.remove(a) } })
        Ui.shell.menu(a.name, options)
    }

    Notice {
        visible: Accounts.loaded && !page.known
        warning: true
        text: Accounts.error !== "" ? Accounts.error : qsTr("This session does not belong to a PolarisOS account.")
    }
    ActionRow {
        navId: "acc:retry"
        visible: Accounts.loaded && !page.known
        label: qsTr("Try again")
        onActivated: Accounts.refresh()
    }
    Row {
        visible: page.known
        x: Theme.px(8)
        height: Theme.px(68)
        spacing: Theme.px(14)
        Avatar { account: page.me; size: 56; anchors.verticalCenter: parent.verticalCenter }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            Label { text: page.me.name || ""; size: 17; font.weight: Font.DemiBold; width: Math.min(implicitWidth, page.width - Theme.px(90)) }
            Label { text: page.known ? page.role(page.me) : ""; size: 13; color: Theme.dim }
        }
    }
    ActionRow {
        id: nameRow
        navId: "acc:name"
        visible: page.known
        label: qsTr("Your name")
        value: page.me.name || ""
        onActivated: page.rename(page.me)
    }
    SwatchRow {
        navId: "acc:color"
        visible: page.known
        label: qsTr("Profile colour")
        colors: page.tones
        current: page.known ? page.me.avatar.color : ""
        onChosen: function (c) { page.send({ op: "set_avatar", id: page.me.id, color: c }) }
    }
    ActionRow {
        navId: "acc:picture"
        visible: page.known
        label: qsTr("Profile picture")
        value: page.known && page.me.avatar.image !== "" ? qsTr("Picture") : qsTr("Initial")
        onActivated: page.pictureMenu(page.me)
    }
    ActionRow {
        navId: "acc:pin"
        visible: page.known
        label: "PIN"
        value: page.me.has_pin ? qsTr("On") : qsTr("Off")
        onActivated: page.ownPin()
    }
    ActionRow {
        navId: "acc:session"
        visible: page.known
        label: qsTr("Environment after signing in")
        description: qsTr("Picture overscan works only in PolarisOS.")
        value: page.known ? page.sessionName(page.me.session) : ""
        onActivated: page.sessionMenu()
    }
    ActionRow {
        navId: "acc:autologin"
        visible: page.admin
        label: qsTr("Sign in automatically after the start")
        description: page.me.has_pin ? qsTr("This skips the PIN of your account.") : ""
        toggle: true
        on: page.known && Accounts.autologin === page.me.id
        onActivated: page.setAutologin(page.me, !on)
    }
    Notice {
        visible: page.admin && page.openAdmin
        warning: true
        text: qsTr("An administrator has no PIN, so anyone at the television can manage accounts and change PINs. Setting one is recommended.")
    }
    Label {
        visible: page.admin && page.others.length > 0
        width: parent.width
        height: Theme.px(34)
        verticalAlignment: Text.AlignBottom
        text: qsTr("Other accounts")
        size: 14
        font.weight: Font.DemiBold
    }
    Repeater {
        model: page.admin ? page.others : []
        ActionRow {
            required property var modelData
            navId: "acc:user:" + modelData.id
            icon: "user"
            label: modelData.name
            description: page.role(modelData) + (modelData.logged_in ? " · " + qsTr("signed in") : "")
            value: modelData.locked_for > 0 ? qsTr("Locked for %1").arg(Accounts.waitText(modelData.locked_for))
                 : modelData.has_pin ? "PIN" : qsTr("No PIN")
            onActivated: page.manage(modelData)
        }
    }
    ActionRow {
        navId: "acc:add"
        visible: page.admin
        icon: "plus"
        label: qsTr("Add account")
        onActivated: Ui.shell.open("accountform")
    }
    Notice {
        text: qsTr("Each account has its own applications, service logins and look. Picture overscan and the network are shared by the whole device.")
    }
}
