// Settings: categories on the left, the chosen page on the right.
import QtQuick
import "nav.js" as Nav

Page {
    id: screen
    title: qsTr("Settings")
    icon: "settings"
    property string page: "picture"
    ownsCredit: page === "about"
    readonly property var pages: [
        { id: "picture", name: qsTr("Picture"), icon: "display" },
        { id: "wifi", name: "Wi-Fi", icon: "wifi" },
        { id: "bluetooth", name: "Bluetooth", icon: "bluetooth" },
        { id: "audio", name: qsTr("Sound"), icon: "volume" },
        { id: "browser", name: qsTr("Browser and ads"), icon: "shield" },
        { id: "remote", name: qsTr("Remote control"), icon: "phone" },
        { id: "appearance", name: qsTr("Appearance"), icon: "palette" },
        { id: "language", name: qsTr("Language"), icon: "globe" },
        { id: "experimental", name: qsTr("Experimental"), icon: "flask" },
        { id: "power", name: qsTr("Power"), icon: "power" },
        { id: "about", name: qsTr("About"), icon: "info" }
    ]
    defaultItem: {
        var count = categories.count
        for (var i = 0; i < count; ++i)
            if (pages[i].id === page)
                return categories.itemAt(i)
        return null
    }

    function pageComponent(id) {
        return ({ picture: pictureC, wifi: wifiC, bluetooth: bluetoothC, audio: audioC, browser: browserC,
                  remote: remoteC, appearance: appearanceC, language: languageC, experimental: experimentalC,
                  power: powerC, about: aboutC })[id] || pictureC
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
        if (loader.item.preferred && loader.item.preferred.visible)
            return focusItem(loader.item.preferred)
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

    TvFlick {
        id: sidebar
        readonly property bool navFallback: true
        readonly property Item navPreferred: screen.defaultItem
        x: screen.side - Theme.px(12)
        width: Theme.px(262)
        height: parent.height
        contentWidth: width
        contentHeight: list.height + Theme.px(16)
        Column {
            id: list
            x: Theme.px(12)
            y: Theme.px(8)
            width: parent ? Theme.px(236) : 0
            spacing: Theme.px(3)
            Repeater {
                id: categories
                model: screen.pages
                Pill {
                    required property var modelData
                    navId: "cat:" + modelData.id
                    width: list.width
                    height: Theme.px(Cfg ? 38 : 38)
                    alignLeft: true
                    flat: true
                    pad: 14
                    radius: Theme.px(11)
                    textSize: 15
                    focusScale: 1.03
                    text: modelData.name
                    icon: modelData.icon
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
        anchors { left: sidebar.right; leftMargin: Theme.px(14); right: parent.right; rightMargin: screen.side - Theme.px(14); top: parent.top; bottom: parent.bottom }
        contentWidth: width
        contentHeight: loader.height + Theme.px(24)
        revealAbove: Theme.px(52)
        Loader {
            id: loader
            x: Theme.px(14)
            y: Theme.px(6)
            width: pane.width - Theme.px(28)
            sourceComponent: screen.pageComponent(screen.page)
            onSourceComponentChanged: {
                pane.settle()
                pane.contentY = 0
            }
        }
    }

    Component { id: pictureC; PicturePage {} }
    Component { id: wifiC; WifiPage {} }
    Component { id: bluetoothC; BluetoothPage {} }
    Component { id: audioC; AudioPage {} }
    Component { id: browserC; BrowserPage {} }
    Component { id: remoteC; RemotePage {} }
    Component { id: appearanceC; AppearancePage {} }
    Component { id: languageC; LanguagePage {} }
    Component { id: experimentalC; ExperimentalPage {} }
    Component { id: powerC; PowerPage {} }
    Component { id: aboutC; AboutPage {} }
}
