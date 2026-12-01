// Root of the user interface: home screen, the stack of screens above it and shared actions.
import QtQuick
import "nav.js" as Nav

Item {
    id: shell
    objectName: "shell"

    property var stack: []                       // screens above the home screen, bottom to top
    readonly property Item home: homeLoader.item
    property bool hideRecent: false              // screenshot runs only
    readonly property var recent: hideRecent ? [] : Catalog.recent
    property var knownBeforeAdd: null
    readonly property Item focused: Window.activeFocusItem
    readonly property bool creditVisible: {
        for (var i = stack.length - 1; i >= 0; --i) {
            if (stack[i].ownsCredit)
                return false
            if (stack[i].opaque)
                break
        }
        return true
    }
    readonly property var runningIds: {
        var all = Catalog.all   // re-evaluate when the catalog changes
        var ids = []
        var w = Comp.windows
        for (var i = 0; i < w.length; ++i) {
            if (w[i].home || w[i].app_id === "polaris-shell")
                continue
            var a = Catalog.appForWindow(w[i].app_id || "", w[i].title || "")
            if (a.id)
                ids.push(a.id)
        }
        return ids
    }
    readonly property var openWindows: Comp.windows.filter(function (w) { return !w.home && w.app_id !== "polaris-shell" })

    Binding {
        target: Theme
        property: "u"
        value: Math.max(0.1, Math.min(shell.width / 1280, shell.height / 720))
    }

    // ---- screen stack ---------------------------------------------------------------
    function componentFor(name) {
        return ({ settings: settingsC, store: storeC, apps: appsC, details: detailsC, addapp: addAppC,
                  switcher: switcherC, quick: quickC, menu: menuC, confirm: confirmC, keyboard: keyboardC,
                  wizard: wizardC, picker: pickerC, welcome: welcomeC })[name]
    }
    function topScreen() { return stack.length ? stack[stack.length - 1] : home }
    function topName() { return stack.length ? stack[stack.length - 1].objectName : "home" }
    function updateVisibility() {
        var covered = false
        for (var i = stack.length - 1; i >= 0; --i) {
            stack[i].visible = !covered
            covered = covered || stack[i].opaque
        }
        homeLoader.visible = !covered
    }
    function open(name, props) {
        var obj = componentFor(name).createObject(layer, props || {})
        if (!obj) {
            console.warn("cannot open screen", name)
            return null
        }
        obj.objectName = name
        obj.closeRequested.connect(function () { shell.close(obj) })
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
        if (inside && f.tvFocusable === true && f.visible)
            return
        if (inside && f === screen && screen.items().length === 0)
            return
        screen.restore()
    }
    onFocusedChanged: Qt.callLater(ensureFocus)
    onWidthChanged: Qt.callLater(revealFocus)
    onHeightChanged: Qt.callLater(revealFocus)

    // ---- shared actions -------------------------------------------------------------
    function toast(message, isError) { toastItem.show(message, isError === true) }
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
    function launch(app) {
        if (!app || !app.id)
            return
        if (app.installed === false || app.needsSetup === true) {
            open("details", { appId: app.id })
            return
        }
        Catalog.launch(app.id)
        toast(qsTr("Starting %1…").arg(app.name), false)
    }
    function removeFromHome(id) {
        if (!Catalog.removeFromHome(id))
            toast(qsTr("At least one application has to stay on the home screen."), true)
    }
    function closeApp(id) {
        var w = openWindows
        for (var i = 0; i < w.length; ++i)
            if (Catalog.appForWindow(w[i].app_id || "", w[i].title || "").id === id)
                Comp.closeWindow(w[i].id)
    }
    function appMenu(app, fromHomeRow) {
        if (!app || !app.id)
            return
        var options = [{ text: qsTr("Open"), icon: "check", action: function () { shell.launch(app) } }]
        if (runningIds.indexOf(app.id) >= 0)
            options.push({ text: qsTr("Close application"), icon: "power", action: function () { shell.closeApp(app.id) } })
        if (Catalog.isOnHome(app.id)) {
            if (fromHomeRow) {
                options.push({ text: qsTr("Move"), icon: "apps", action: function () { shell.home.startMove(app.id) } })
                options.push({ text: qsTr("Move to the beginning"), icon: "star",
                               action: function () { Catalog.moveToStart(app.id) } })
            }
            options.push({ text: qsTr("Remove from home screen"), icon: "mute",
                           action: function () { shell.removeFromHome(app.id) } })
        } else {
            options.push({ text: qsTr("Add to home screen"), icon: "plus", action: function () { Catalog.addToHome(app.id) } })
        }
        options.push({ text: qsTr("Details"), icon: "info", action: function () { shell.open("details", { appId: app.id }) } })
        menu(app.name, options)
    }
    function powerAction(action) {
        var title = action === "suspend" ? qsTr("Sleep") : action === "reboot" ? qsTr("Restart") : qsTr("Shut down")
        var question = action === "suspend" ? qsTr("Put the device to sleep?")
                     : action === "reboot" ? qsTr("Restart the device now?") : qsTr("Shut down the device now?")
        confirm(title, question, title, function () { Sys.power(action) })
    }
    function powerMenu() {
        menu(qsTr("Power"), [
            { text: qsTr("Sleep"), icon: "sleep", action: function () { shell.powerAction("suspend") } },
            { text: qsTr("Restart"), icon: "restart", action: function () { shell.powerAction("reboot") } },
            { text: qsTr("Shut down"), icon: "power", action: function () { shell.powerAction("poweroff") } }
        ])
    }
    function goHome() {
        closeAll()
        Picture.setCalibration(false)
        Catalog.refresh()
        if (home) {
            home.reset()
            home.focusDefault()
        }
    }
    // running applications; fromApp = opened from an application, so "back" returns to it
    function showOverview(fromApp) {
        if (topName() === "switcher") {
            if (fromApp)
                topScreen().fromApp = true
            return
        }
        if (fromApp)
            closeAll() // whatever was left open in the shell predates the application
        open("switcher", { fromApp: fromApp })
    }
    function backToApp() {
        var id = Comp.lastApp
        if (!id)
            return
        closeAll()
        Comp.activate(id)
    }
    // the on-screen keyboard types into an application, so return to it first
    function openKeyboard() {
        if (!Comp.lastApp) {
            toast(qsTr("Open an application first. The keyboard types into it."), false)
        } else if (!Host.keyboardAvailable()) {
            toast(qsTr("The on-screen keyboard is not installed."), true)
        } else {
            backToApp()
            if (!Host.startKeyboard())
                toast(qsTr("The on-screen keyboard could not be started."), true)
        }
    }
    function toggleQuick() {
        if (topName() === "quick")
            close(topScreen())
        else
            open("quick")
    }
    function editHome() {
        closeAll()
        home.startEdit()
    }
    function ago(timestamp, now) {
        if (!timestamp)
            return ""
        var s = now.getTime() / 1000 - timestamp
        if (s < 90)
            return qsTr("just now")
        if (s < 3600)
            return qsTr("%1 min ago").arg(Math.floor(s / 60))
        if (s < 86400)
            return qsTr("%1 h ago").arg(Math.floor(s / 3600))
        if (s < 172800)
            return qsTr("yesterday")
        return new Date(timestamp * 1000).toLocaleDateString(Theme.locale, "d. M.")
    }
    function greeting(now) {
        var h = now.getHours()
        if (h < 4 || h >= 18)
            return qsTr("Good evening")
        return h < 10 ? qsTr("Good morning") : qsTr("Good afternoon")
    }

    // used by the automated screenshot run
    function showScene(name) {
        closeAll()
        hideRecent = name === "home-empty"
        Picture.setCalibration(false)
        home.reset()
        home.focusDefault()
        if (name === "home-edit") {
            home.startEdit()
        } else if (name === "apps") {
            open("apps")
        } else if (name === "app-menu") {
            appMenu(Catalog.home[0], true)
        } else if (name === "panel-games") {
            home.section = "games"
            home.focusNav("side:games")
        } else if (name === "settings-appearance" || name.indexOf("settings-") === 0) {
            var s = open("settings", { page: name.slice(9) })
            s.focusContent()
        } else if (name === "wizard") {
            open("wizard", { step: 1 })
        } else if (name === "wizard-confirm") {
            open("wizard", { step: 5 })
        } else if (name === "store") {
            open("store")
        } else if (name === "store-detail") {
            open("store")
            open("details", { appId: "steam" })
        } else if (name === "store-add") {
            open("store")
            open("addapp", { appName: "Moje televize", url: "https://tv.example.org" })
        } else if (name === "keyboard") {
            input(qsTr("Web address"), "https://tv.example.org", {}, function () {})
        } else if (name === "switcher") {
            open("switcher")
        } else if (name === "quick") {
            open("quick")
        } else if (name === "confirm") {
            powerAction("poweroff")
        } else if (name === "picker") {
            open("picker")
        } else if (name === "welcome") {
            open("welcome")
        }
        toastItem.hide()
    }

    // ---- layers ---------------------------------------------------------------------
    Wallpaper { anchors.fill: parent }

    Loader {
        id: homeLoader
        anchors.fill: parent
        focus: true
        sourceComponent: Cfg.ui.layout === "panel" ? panelC : kinoC
        onLoaded: if (shell.stack.length === 0) Qt.callLater(function () { if (shell.stack.length === 0 && shell.home) shell.home.focusDefault() })
    }

    Item { id: layer; anchors.fill: parent }

    Credit {
        visible: shell.creditVisible
        strong: Cfg.ui.wallpaperImage !== ""
        anchors { right: parent.right; bottom: parent.bottom; rightMargin: Theme.px(24); bottomMargin: Theme.px(4) }
    }

    Toast { id: toastItem; anchors.fill: parent }

    Component { id: kinoC; KinoHome {} }
    Component { id: panelC; PanelHome {} }
    Component { id: settingsC; SettingsScreen {} }
    Component { id: storeC; StoreScreen {} }
    Component { id: appsC; AppsScreen {} }
    Component { id: detailsC; AppDetails {} }
    Component { id: addAppC; AddApp {} }
    Component { id: switcherC; Switcher {} }
    Component { id: quickC; QuickPanel {} }
    Component { id: menuC; ListMenu {} }
    Component { id: confirmC; ConfirmDialog {} }
    Component { id: keyboardC; OnScreenKeyboard {} }
    Component { id: wizardC; Wizard {} }
    Component { id: pickerC; ImagePicker {} }
    Component { id: welcomeC; Welcome {} }

    Connections {
        target: Comp
        function onHomeRequested() { shell.goHome() }
        function onOverviewRequested(from) { shell.showOverview(from > 0) }
        function onMenuRequested() { shell.toggleQuick() }
        function onCommandFailed(message) { shell.toast(message, true) }
    }
    Connections {
        target: Sys
        function onFailed(message) { shell.toast(message, true) }
        function onWifiConnectFailed(ssid, message) { shell.toast(qsTr("Could not connect to %1. %2").arg(ssid).arg(message), true) }
    }
    Connections {
        target: Cfg
        function onSaveFailed(message) { shell.toast(message, true) }
    }
    Connections {
        target: Catalog
        function onActionFinished(action, id, ok, message) {
            if (!ok) {
                if (action === "add")
                    shell.knownBeforeAdd = null
                shell.toast(message, true)
                return
            }
            var name = Catalog.app(id).name || id
            if (action === "install")
                shell.toast(qsTr("%1 has been installed.").arg(name), false)
            else if (action === "uninstall")
                shell.toast(qsTr("%1 has been uninstalled.").arg(name), false)
            else if (action === "remove")
                shell.toast(qsTr("The application has been removed."), false)
            else if (action === "add")
                shell.toast(qsTr("The application has been added."), false)
        }
        function onAppsChanged() {
            // a newly added web application goes straight to the home screen
            if (shell.knownBeforeAdd === null)
                return
            var known = shell.knownBeforeAdd
            var fresh = Catalog.all.filter(function (a) { return a.custom && known.indexOf(a.id) < 0 })
            if (fresh.length === 0)
                return
            shell.knownBeforeAdd = null
            fresh.forEach(function (a) { Catalog.addToHome(a.id) })
        }
        function onLoadedChanged() {
            if (shell.stack.length === 0 && shell.home)
                Qt.callLater(function () { if (shell.stack.length === 0) shell.home.focusDefault() })
        }
    }
    // coming back from an application: pick up the new "recently used" order
    Connections {
        target: shell.Window.window
        function onActiveChanged() { if (shell.Window.window.active) Catalog.refresh() }
    }

    Component.onCompleted: {
        Ui.shell = shell
        if (!Host.welcomed)
            Qt.callLater(function () { shell.open("welcome") })
    }
}
