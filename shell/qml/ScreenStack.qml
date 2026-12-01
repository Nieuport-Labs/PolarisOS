// What the home screen and the login screen share: a base screen, a stack of screens
// above it, dialogs, the PIN pad and messages.
import QtQuick
import "nav.js" as Nav

Item {
    id: root

    property var stack: []                       // screens above the base screen, bottom to top
    property Component baseComponent
    property var screens: ({})                   // further screens by name
    readonly property Item home: baseLoader.item
    readonly property Item focused: Window.activeFocusItem
    onWidthChanged: Qt.callLater(revealFocus)
    onHeightChanged: Qt.callLater(revealFocus)

    Binding {
        target: Theme
        property: "u"
        value: Math.max(0.1, Math.min(root.width / 1280, root.height / 720)) * Theme.interfaceScale
    }

    function componentFor(name) {
        return screens[name] || ({ menu: menuC, confirm: confirmC, keyboard: keyboardC, wizard: wizardC,
                                   pin: pinC, adminpick: adminC, accountform: accountFormC })[name]
    }
    function topScreen() { return stack.length ? stack[stack.length - 1] : home }
    function topName() { return stack.length ? stack[stack.length - 1].objectName : "home" }
    function find(name) {
        for (var i = stack.length - 1; i >= 0; --i)
            if (stack[i].objectName === name)
                return stack[i]
        return null
    }
    function updateVisibility() {
        var covered = false
        for (var i = stack.length - 1; i >= 0; --i) {
            stack[i].visible = !covered
            covered = covered || stack[i].opaque
        }
        baseLoader.visible = !covered
        Theme.wall = !covered
    }
    function open(name, props) {
        var component = componentFor(name)
        var obj = component ? component.createObject(layer, props || {}) : null
        if (!obj) {
            console.warn("cannot open screen", name)
            return null
        }
        obj.objectName = name
        obj.closeRequested.connect(function () { root.close(obj) })
        stack = stack.concat([obj])
        updateVisibility()
        obj.forceActiveFocus()
        obj.focusDefault()
        Qt.callLater(revealFocus)
        return obj
    }
    function close(obj) {
        var i = stack.indexOf(obj)
        if (i < 0)
            return
        var next = stack.slice()
        next.splice(i, 1)
        stack = next
        obj.visible = false
        updateVisibility()
        if (topScreen())
            topScreen().restore()
        obj.destroy()
    }
    function closeAll() {
        var old = stack
        stack = []
        for (var i = old.length - 1; i >= 0; --i) {
            old[i].visible = false
            old[i].destroy()
        }
        updateVisibility()
        if (home)
            home.restore()
    }
    function revealFocus() {
        if (focused && focused.tvFocusable === true)
            Nav.reveal(focused)
    }
    // a rebuilt list or a closed screen must never leave the remote without a selection
    function ensureFocus() {
        var screen = topScreen()
        if (!screen)
            return
        var f = focused
        var inside = false
        for (var p = f; p; p = p.parent)
            if (p === screen)
                inside = true
        if (inside && f.tvFocusable === true && f.visible && f.navEnabled)
            return
        if (inside && f === screen && screen.items().length === 0)
            return
        screen.restore()
    }
    onFocusedChanged: Qt.callLater(ensureFocus)

    // ---- shared dialogs ---------------------------------------------------------------
    function toast(message, isError) { toastItem.show(message, isError === true) }
    function hideToast() { toastItem.hide() }
    readonly property string startingId: starterItem.appId
    function showStarting(id, text, limitSeconds) {
        toastItem.hide()
        starterItem.show(id, text, limitSeconds)
    }
    function hideStarting() { starterItem.hide() }
    function menu(title, options) { return open("menu", { title: title, options: options }) }
    function confirm(title, message, okText, onYes) {
        return open("confirm", { title: title, message: message, okText: okText, accept: onYes })
    }
    function input(title, value, extra, onDone) {
        var props = { title: title, initial: value || "", done: onDone }
        for (var k in extra)
            props[k] = extra[k]
        return open("keyboard", props)
    }
    function powerAction(action) {
        var title = action === "suspend" ? qsTr("Sleep") : action === "reboot" ? qsTr("Restart") : qsTr("Shut down")
        var question = action === "suspend" ? qsTr("Put the device to sleep?")
                     : action === "reboot" ? qsTr("Restart the device now?") : qsTr("Shut down the device now?")
        confirm(title, question, title, function () { Sys.power(action) })
    }
    // a new PIN, typed twice
    function askNewPin(account, done) {
        var first = ""
        var pad = open("pin", { account: account, heading: qsTr("New PIN"), hint: qsTr("4 to 8 digits") })
        pad.submit = function (pin) {
            if (first === "") {
                first = pin
                pad.heading = qsTr("Repeat the PIN")
                pad.digits = pin.length
                pad.hint = ""
                pad.message = ""
                pad.clear()
            } else if (pin === first) {
                root.close(pad)
                done(pin)
            } else {
                first = ""
                pad.heading = qsTr("New PIN")
                pad.digits = 0
                pad.hint = qsTr("4 to 8 digits")
                pad.fail(qsTr("The PINs differ. Try again."))
            }
        }
        return pad
    }
    // On the login screen anybody can stand in front of the television: the service then
    // wants an administrator (and that account's PIN) to confirm the change.
    function adminRequest(request, done) {
        Accounts.request(root, request, function (reply) {
            if (!reply.ok && reply.error === "admin_auth_required")
                root.confirmAsAdmin(request, done)
            else
                done(reply)
        })
    }
    function confirmAsAdmin(request, done) {
        var picker = open("adminpick")
        picker.chosen = function (admin) {
            root.close(picker)
            var send = function (auth, then) {
                var copy = Object.assign({}, request)
                copy.auth = auth
                Accounts.request(root, copy, then)
            }
            if (!admin.has_pin) {
                send({ admin: admin.id }, done)
                return
            }
            var pad = root.open("pin", { account: admin, heading: admin.name,
                                         hint: qsTr("Administrator PIN"), digits: admin.pin_length })
            if (admin.locked_for > 0)
                pad.lock(admin.locked_for)
            pad.submit = function (pin) {
                pad.busy = true
                send({ admin: admin.id, pin: pin }, function (reply) {
                    if (root.stack.indexOf(pad) < 0) { // the user went back meanwhile
                        done(reply)
                        return
                    }
                    pad.busy = false
                    if (!reply.ok && reply.error === "locked") {
                        pad.lock(reply.retry_after || 30)
                    } else if (!reply.ok && (reply.error === "bad_pin" || reply.error === "bad_pin_format")) {
                        pad.fail(reply.text)
                    } else {
                        root.close(pad)
                        done(reply)
                    }
                })
            }
        }
    }

    // ---- layers ----------------------------------------------------------------------
    Loader {
        id: baseLoader
        anchors.fill: parent
        focus: true
        sourceComponent: root.baseComponent
        onLoaded: if (root.stack.length === 0) Qt.callLater(function () { if (root.stack.length === 0 && root.home) root.home.focusDefault() })
    }
    Item { id: layer; anchors.fill: parent }
    Starting { id: starterItem; anchors.fill: parent; z: 10 }
    Toast { id: toastItem; anchors.fill: parent; z: 11 }

    Component { id: menuC; ListMenu {} }
    Component { id: confirmC; ConfirmDialog {} }
    Component { id: keyboardC; OnScreenKeyboard {} }
    Component { id: wizardC; Wizard {} }
    Component { id: pinC; PinPad {} }
    Component { id: adminC; AdminPick {} }
    Component { id: accountFormC; AccountForm {} }

    Connections {
        target: Sys
        function onFailed(message) { root.toast(message, true) }
        function onWifiConnectFailed(ssid, message) { root.toast(qsTr("Could not connect to %1. %2").arg(ssid).arg(message), true) }
    }
    Connections {
        target: Cfg
        function onSaveFailed(message) { root.toast(message, true) }
    }
    Connections {
        target: Comp
        function onCommandFailed(message) { root.toast(message, true) }
    }
    Connections {
        target: Picture
        function onFailed(message) { root.toast(message, true) }
    }
    Connections {
        target: Accounts
        function onFailed(message) { root.toast(message, true) }
    }
}
