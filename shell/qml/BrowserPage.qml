import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Apps and browser")
    property bool homeActions: true      // the setup wizard leaves these out

    ActionRow {
        navId: "apps:arrange"
        visible: page.homeActions
        icon: "apps"
        label: qsTr("Arrange the home screen")
        description: qsTr("Tip: holding OK on a tile offers the same actions.")
        onActivated: Ui.shell.editHome()
    }
    ActionRow {
        navId: "apps:store"
        visible: page.homeActions
        icon: "store"
        label: qsTr("Browse the Store")
        onActivated: Ui.shell.open("store")
    }

    ActionRow {
        navId: "browser:adblock"
        icon: "shield"
        label: qsTr("Ad blocking")
        description: qsTr("Blocks ads and trackers in web applications.")
        toggle: true
        on: Cfg.browser.adblock
        onActivated: Cfg.set("browser.adblock", !Cfg.browser.adblock)
    }
    ChoiceRow {
        navId: "provider"
        label: qsTr("Blocker")
        enabledChoice: Cfg.browser.adblock
        options: [{ value: "builtin", label: qsTr("Built-in (Brave Shields)") }, { value: "ublock", label: "uBlock Origin Lite" }]
        current: Cfg.browser.adblockProvider
        onChosen: function (v) { Cfg.set("browser.adblockProvider", v) }
    }
    ChoiceRow {
        navId: "engine"
        label: qsTr("Browser engine")
        options: [{ value: "auto", label: qsTr("Automatic") }, { value: "brave", label: "Brave" }, { value: "chromium", label: "Chromium" }]
        current: Cfg.browser.engine
        onChosen: function (v) { Cfg.set("browser.engine", v) }
    }
    Notice { text: qsTr("Automatic uses Brave when it is installed, otherwise Chromium. Changes apply the next time an application starts.") }

    // Brave is not part of the system: it is downloaded for the signed-in account
    readonly property var brave: Catalog.engines.brave || ({})
    readonly property bool braveBusy: Catalog.busy.indexOf("engine:brave") >= 0 || brave.progress >= 0

    Component.onCompleted: Catalog.refreshEngines()
    Timer {
        running: page.braveBusy
        repeat: true
        interval: 1000
        onTriggered: Catalog.refreshEngines()
    }

    ActionRow {
        navId: "engine:install"
        visible: page.brave.source !== "system"
        icon: "globe"
        label: page.braveBusy ? qsTr("Downloading Brave…")
             : page.brave.installed ? qsTr("Update Brave") : qsTr("Download Brave")
        description: page.braveBusy ? qsTr("You can leave this page, the download goes on.")
             : qsTr("Recommended for protected video such as Netflix. About 220 MB from the official Brave releases on GitHub.")
        value: page.braveBusy ? (page.brave.progress >= 0 ? page.brave.progress + " %" : "")
             : page.brave.version || ""
        chevron: !page.braveBusy
        onActivated: if (!page.braveBusy) Catalog.installEngine("brave")
    }
    ActionRow {
        navId: "engine:remove"
        visible: page.brave.source === "user" && !page.braveBusy
        icon: "close"
        label: qsTr("Remove Brave")
        description: qsTr("Sign-ins made in Brave are kept.")
        onActivated: Catalog.uninstallEngine("brave")
    }
}
