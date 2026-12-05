// Root of the user interface in a signed in session: the home screen and its actions.
import QtQuick

ScreenStack {
    id: shell
    objectName: "shell"

    property bool hideRecent: false              // screenshot runs only
    property bool hideMedia: false               // screenshot runs only
    readonly property var recent: hideRecent ? [] : Catalog.recent
    readonly property var media: hideMedia ? [] : Media.items
    property var knownBeforeAdd: null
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

    baseComponent: Component { Home {} }
    screens: ({ settings: settingsC, store: storeC, apps: appsC, details: detailsC, addapp: addAppC,
                switcher: switcherC, quick: quickC, picker: pickerC, setup: setupC, side: sideC,
                account: accountC, mediadetails: mediaDetailsC, mediaadd: mediaAddC, plexlink: plexC })

    onRunningIdsChanged: if (startingId !== "" && runningIds.indexOf(startingId) >= 0)
        hideStarting()

    function launch(app) {
        if (!app || !app.id)
            return
        if (app.installed === false || app.needsSetup === true) {
            open("details", { appId: app.id })
            return
        }
        // Steam fetches its client on the first start, long before it shows a window
        var first = app.id === "steam" && !recent.some(function (r) { return r.id === app.id })
        var running = runningIds.indexOf(app.id) >= 0
        Catalog.launch(app.id)
        if (!running)
            showStarting(app.id, first ? qsTr("The first start of Steam downloads an update and can take several minutes.")
                                       : qsTr("Starting %1…").arg(app.name), first ? 900 : 60)
    }
    function play(item) {
        if (!item || !item.id)
            return
        Media.play(item.id)
        toast(qsTr("Starting %1…").arg(item.title), false)
    }
    function mediaFacts(item) {
        var out = []
        if (item.year)
            out.push(String(item.year))
        if (item.genres && item.genres.length)
            out.push(item.genres[0])
        if (item.subtitle)
            out.push(item.subtitle)
        if (item.minutesLeft > 0)
            out.push(qsTr("%1 min left").arg(item.minutesLeft))
        return out
    }
    function mediaHint() {
        if (!Media.installed)
            return ""
        if (Media.states.length === 0)
            return qsTr("Unfinished films and series appear here once a Jellyfin, Emby or Plex server is connected.")
        return Media.error !== "" ? Media.error : qsTr("There is nothing to continue watching at the moment.")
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
            // a second press leaves the overview: back to the application it came from,
            // otherwise to the screen below it (home, settings, ...)
            var overview = topScreen()
            if (fromApp)
                overview.fromApp = true
            if (overview.returns)
                backToApp()
            else
                overview.closeRequested()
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
        hideMedia = name === "home-empty" || name === "home-lastused"
        Picture.setCalibration(false)
        home.reset()
        home.focusDefault()
        if (name === "home-rows") {
            home.focusSection(0)
        } else if (name === "home-scrolled") {
            home.focusSection(0)
            var list = home.rows[0].focusables()
            home.focusItem(list[Math.min(5, list.length - 1)])
        } else if (name === "home-apps") {
            home.focusSection(home.rows.length - 1)
        } else if (name === "home-edit") {
            home.startEdit()
        } else if (name === "side") {
            open("side")
        } else if (name === "account") {
            home.focusNav("nav:account")
            open("account")
        } else if (name === "media-details") {
            open("mediadetails", { item: media[0] })
        } else if (name === "media-add") {
            open("settings", { page: "media" })
            open("mediaadd")
        } else if (name === "plex-link") {
            open("plexlink")
        } else if (name === "apps") {
            open("apps")
        } else if (name === "app-menu") {
            appMenu(Catalog.home[0], true)
        } else if (name.indexOf("settings-") === 0) {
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
            open("switcher", { fromApp: true })
        } else if (name === "quick") {
            open("quick")
        } else if (name === "confirm") {
            powerAction("poweroff")
        } else if (name === "picker") {
            open("picker")
        } else if (name === "pin") {
            open("pin", { account: Accounts.me, heading: qsTr("Current PIN"), digits: 4 })
        } else if (name === "account-form") {
            open("accountform")
        } else if (name.indexOf("setup-") === 0) {
            var w = open("setup")
            w.show(name.slice(6))
        }
        hideToast()
    }

    Component { id: settingsC; SettingsScreen {} }
    Component { id: storeC; StoreScreen {} }
    Component { id: appsC; AppsScreen {} }
    Component { id: detailsC; AppDetails {} }
    Component { id: addAppC; AddApp {} }
    Component { id: switcherC; Switcher {} }
    Component { id: quickC; QuickPanel {} }
    Component { id: pickerC; ImagePicker {} }
    Component { id: setupC; SetupWizard {} }
    Component { id: sideC; SideMenu {} }
    Component { id: accountC; AccountMenu {} }
    Component { id: mediaDetailsC; MediaDetails {} }
    Component { id: mediaAddC; MediaAdd {} }
    Component { id: plexC; PlexLink {} }

    Connections {
        target: Comp
        function onHomeRequested() { shell.goHome() }
        function onOverviewRequested(from) { shell.showOverview(from > 0) }
        function onMenuRequested() { shell.showOverview(false) }
    }
    Connections {
        target: Media
        function onFailed(message) { shell.toast(message, true) }
    }
    Connections {
        target: Catalog
        function onActionFinished(action, id, ok, message) {
            if (action === "launch" && !ok && id === shell.startingId)
                shell.hideStarting()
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
            else if (action === "engine-install")
                shell.toast(qsTr("Brave is ready. It is used the next time an application starts."), false)
            else if (action === "engine-uninstall")
                shell.toast(qsTr("Brave has been removed."), false)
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
        function onActiveChanged() {
            if (shell.Window.window.active) {
                Catalog.refresh()
                Accounts.refresh()
                Media.poll()
            }
        }
    }

    Component.onCompleted: {
        Ui.shell = shell
        if (!Host.welcomed)
            Qt.callLater(function () { shell.open("setup") })
    }
}
