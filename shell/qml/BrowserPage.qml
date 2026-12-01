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
}
