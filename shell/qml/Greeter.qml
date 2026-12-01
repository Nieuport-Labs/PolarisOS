// The login screen (polaris-shell --greeter): nobody is signed in, so nothing here
// starts applications or reaches files.
import QtQuick

ScreenStack {
    id: greeter
    objectName: "greeter"

    property bool finished: false        // signed in: greetd starts the session once we exit
    property bool busy: false
    property string sessionChoice: ""    // environment picked on this screen, "" = the account's own

    baseComponent: Component { AccountPicker {} }
    screens: ({ sessions: sessionsC, setup: setupC })

    // Home and Menu have nothing to lead to here
    function goHome() {}
    function showOverview() {}

    function roleName(account) {
        return account.admin ? qsTr("Administrator") : account.child ? qsTr("Child account") : qsTr("User")
    }
    function sessionName(id) {
        var all = Accounts.sessions
        for (var i = 0; i < all.length; ++i)
            if (all[i].id === id)
                return all[i].name
        return "PolarisOS"
    }
    function choose(account) {
        if (busy || finished)
            return
        if (!account.has_pin) {
            login(account.id, "", null)
            return
        }
        var pad = open("pin", { account: account, heading: account.name, digits: account.pin_length })
        if (account.locked_for > 0)
            pad.lock(account.locked_for)
        pad.submit = function (pin) { greeter.login(account.id, pin, pad) }
    }
    function login(id, pin, pad, onFailure) {
        if (busy || finished)
            return
        busy = true
        if (pad)
            pad.busy = true
        Picture.flush()
        Accounts.login(greeter, id, pin, sessionChoice, function (reply) {
            if (reply.ok) {
                greeter.finished = true
                greeter.toast(qsTr("Signing in…"), false)
                Qt.quit()
                return
            }
            greeter.busy = false
            var open = pad && greeter.stack.indexOf(pad) >= 0
            if (open) {
                pad.busy = false
                if (reply.error === "locked")
                    pad.lock(reply.retry_after || 30)
                else
                    pad.fail(reply.text)
                if (reply.error === "pin_required" || reply.error === "not_found")
                    greeter.close(pad)
            } else {
                greeter.toast(reply.text, true)
            }
            if (onFailure)
                onFailure(reply)
            Accounts.refresh()
        })
    }
    // the wizard appears while no account exists, and leaves when one was made elsewhere
    function checkFirstRun() {
        if (!Accounts.loaded || !Accounts.available || finished)
            return
        var wizard = find("setup")
        if (Accounts.firstRun && !wizard) {
            closeAll()
            open("setup", { greeter: true })
        } else if (!Accounts.firstRun && wizard && !wizard.creating) {
            closeAll()
            // aim at the new account, not at "Add account", which was all there was before
            Qt.callLater(function () {
                home.lastNavId = ""
                home.lastItem = null
                home.focusDefault()
            })
        }
    }

    // used by the automated screenshot run
    function showScene(name) {
        closeAll()
        sessionChoice = ""
        home.focusDefault()
        if (name === "login-pin") {
            choose(Accounts.list.filter(function (a) { return a.has_pin })[0])
        } else if (name === "login-locked") {
            choose(Accounts.list.filter(function (a) { return a.has_pin })[0])
            topScreen().lock(95)
        } else if (name === "login-sessions") {
            open("sessions")
        } else if (name === "login-add") {
            open("accountform", { name: "Eva" })
        } else if (name === "login-admin") {
            open("adminpick")
        } else if (name.indexOf("wizard-") === 0) {
            var w = open("setup", { greeter: true })
            w.show(name.slice(7))
        }
        hideToast()
    }

    Component { id: sessionsC; SessionPicker {} }
    Component { id: setupC; SetupWizard {} }

    Connections {
        target: Accounts
        function onChanged() { greeter.checkFirstRun() }
        function onLoadedChanged() { greeter.checkFirstRun() }
    }
    Timer {
        interval: 5000
        repeat: true
        running: !greeter.busy && !greeter.finished
        onTriggered: Accounts.refresh()
    }
    Component.onCompleted: {
        Ui.shell = greeter
        Accounts.refreshSessions()
        Qt.callLater(checkFirstRun)
    }
}
