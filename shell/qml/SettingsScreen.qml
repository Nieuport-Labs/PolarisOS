// Settings: categories on the left, the chosen page on the right.
import QtQuick
import "nav.js" as Nav

Page {
    id: screen
    title: qsTr("Settings")
    property string page: "picture"
    readonly property var pages: [
        { id: "picture", name: qsTr("Picture and edges") },
        { id: "accounts", name: qsTr("Accounts") },
        { id: "wifi", name: qsTr("Network") },
        { id: "bluetooth", name: "Bluetooth" },
        { id: "audio", name: qsTr("Sound") },
        { id: "browser", name: qsTr("Apps and browser") },
        { id: "media", name: qsTr("Media servers") },
        { id: "remote", name: qsTr("Controllers") },
        { id: "appearance", name: qsTr("Appearance") },
        { id: "hardware", name: qsTr("Performance and storage") },
        { id: "install", name: qsTr("Install PolarisOS") },
        { id: "updates", name: qsTr("Updates") },
        { id: "system", name: qsTr("System") }
    ].filter(function (p) { return p.id !== "install" || Installer.available })
    defaultItem: {
        var count = categories.count
        for (var i = 0; i < count; ++i)
            if (pages[i].id === page)
                return categories.itemAt(i)
        return null
    }

    function pageComponent(id) {
        return ({ picture: pictureC, accounts: accountsC, wifi: wifiC, bluetooth: bluetoothC, audio: audioC,
                  browser: browserC, media: mediaC, remote: remoteC, appearance: appearanceC,
                  hardware: hardwareC, install: installC, updates: updatesC, system: systemC })[id] || pictureC
    }
    function inContent() {
        for (var p = Window.activeFocusItem; p; p = p.parent)
            if (p === loader)
                return true
        return false
    }
    function focusContent() {
        if (!loader.item)
            return false
        var preferred = loader.item.preferred
        if (preferred && preferred.visible && preferred.navEnabled)
            return focusItem(preferred)
        var list = Nav.collect(loader, [], null)
        return list.length ? focusItem(list[0].item) : false
    }

    // Escape first returns to the category list, then leaves
    backHandler: function () {
        if (!inContent())
            return false
        trail = null
        focusItem(defaultItem)
        return true
    }
    arrowHandler: function (dir) {
        var current = Window.activeFocusItem
        if (current === backButton && dir === "down")
            return focusItem(defaultItem)
        if (dir === "up" && categories.count && current === categories.itemAt(0))
            return focusItem(backButton)
        return false
    }

    TvFlick {
        id: sidebar
        readonly property bool navFallback: true
        readonly property Item navPreferred: screen.defaultItem
        x: screen.side - Theme.px(12)
        width: Theme.px(304)
        height: parent.height
        contentWidth: width
        contentHeight: list.height + Theme.px(16)
        Column {
            id: list
            x: Theme.px(12)
            y: Theme.px(6)
            width: Theme.px(280)
            spacing: Theme.px(2)
            Repeater {
                id: categories
                model: screen.pages
                Pill {
                    required property var modelData
                    navId: "cat:" + modelData.id
                    width: list.width
                    height: Theme.px(44)
                    alignLeft: true
                    flat: true
                    pad: 18
                    radius: Theme.px(16)
                    textSize: 15.5
                    selectedFill: Theme.raised
                    text: modelData.name
                    selected: screen.page === modelData.id
                    onActiveFocusChanged: if (activeFocus) screen.page = modelData.id
                    onActivated: {
                        screen.page = modelData.id
                        screen.focusContent()
                    }
                }
            }
        }
    }

    TvFlick {
        id: pane
        anchors { left: sidebar.right; leftMargin: Theme.px(16); right: parent.right; rightMargin: screen.side - Theme.px(12); top: parent.top; bottom: parent.bottom }
        contentWidth: width
        contentHeight: loader.height + Theme.px(24)
        revealAbove: Theme.px(56)
        Loader {
            id: loader
            x: Theme.px(12)
            y: Theme.px(6)
            width: pane.width - Theme.px(24)
            sourceComponent: screen.pageComponent(screen.page)
            onSourceComponentChanged: {
                pane.settle()
                pane.contentY = 0
            }
        }
    }

    Component { id: pictureC; PicturePage {} }
    Component { id: accountsC; AccountsPage {} }
    Component { id: wifiC; WifiPage {} }
    Component { id: bluetoothC; BluetoothPage {} }
    Component { id: audioC; AudioPage {} }
    Component { id: browserC; BrowserPage {} }
    Component { id: mediaC; MediaPage {} }
    Component { id: remoteC; RemotePage {} }
    Component { id: appearanceC; AppearancePage {} }
    Component { id: hardwareC; HardwarePage {} }
    Component { id: systemC; SystemPage {} }
    Component { id: installC; InstallPage {} }
    Component { id: updatesC; UpdatesPage {} }
}
