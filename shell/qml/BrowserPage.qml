import QtQuick

SettingsPage {
    heading: qsTr("Browser and ads")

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
