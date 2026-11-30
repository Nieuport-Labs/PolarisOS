// Concept A "kino": a large hero for the last used application and rows below it.
import QtQuick

HomeBase {
    id: home
    readonly property var hero: Ui.shell && Ui.shell.recent.length ? Ui.shell.recent[0] : null
    readonly property var recent: Ui.shell ? Ui.shell.recent : []
    readonly property real side: Theme.px(44)
    readonly property real pad: Theme.px(14)
    defaultItem: hero ? openButton : storeButton
    onHeroChanged: if (activeFocus && lastNavId.indexOf("hero:") === 0) Qt.callLater(restore)

    Image {
        anchors.fill: parent
        visible: home.hero !== null
        source: home.hero ? "image://polaris/art/" + Theme.hex(home.hero.color) + "/" + Theme.hex(home.hero.textColor) : ""
        sourceSize: Qt.size(Math.min(1280, Math.max(1, width)), Math.min(720, Math.max(1, height)))
        fillMode: Image.PreserveAspectCrop
        clip: true
    }
    Rectangle {
        anchors.fill: parent
        visible: home.hero !== null
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.0; color: Qt.rgba(0.02, 0.027, 0.047, 0.90) }
            GradientStop { position: 0.6; color: Qt.rgba(0.02, 0.027, 0.047, 0.25) }
            GradientStop { position: 1.0; color: "transparent" }
        }
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.30; color: "transparent" }
            GradientStop { position: 0.88; color: Qt.rgba(0.02, 0.027, 0.047, home.hero ? 0.96 : 0.55) }
            GradientStop { position: 1.0; color: Qt.rgba(0.02, 0.027, 0.047, home.hero ? 0.98 : 0.75) }
        }
    }

    Row {
        id: nav
        x: home.side
        y: Theme.px(22)
        spacing: Theme.px(6)
        Image {
            width: Theme.px(36)
            height: width
            sourceSize: Qt.size(width, height)
            source: "qrc:/branding/icon.svg"
            anchors.verticalCenter: parent.verticalCenter
        }
        Item { width: Theme.px(10); height: 1 }
        Pill { navId: "nav:home"; text: qsTr("Home"); fill: Theme.chip; onActivated: home.focusDefault() }
        Pill { navId: "nav:apps"; text: qsTr("Apps"); flat: true; onActivated: Ui.shell.open("apps") }
        Pill { navId: "nav:store"; text: qsTr("Store"); flat: true; onActivated: Ui.shell.open("store") }
        Pill {
            navId: "nav:running"
            flat: true
            text: Ui.shell && Ui.shell.openWindows.length ? qsTr("Running (%1)").arg(Ui.shell.openWindows.length) : qsTr("Running")
            onActivated: Ui.shell.open("switcher")
        }
        Pill { navId: "nav:settings"; text: qsTr("Settings"); flat: true; onActivated: Ui.shell.open("settings") }
    }
    Row {
        anchors { right: parent.right; rightMargin: home.side; verticalCenter: nav.verticalCenter }
        spacing: Theme.px(16)
        Label {
            text: Theme.now.toLocaleTimeString(Theme.locale, "H:mm")
            display: true
            size: 28
            font.weight: Font.Light
            anchors.verticalCenter: parent.verticalCenter
        }
        Pill { navId: "nav:power"; icon: "power"; pad: 11; onActivated: Ui.shell.powerMenu() }
    }

    Item {
        id: info
        anchors { left: parent.left; right: parent.right; top: nav.bottom; bottom: rows.top; leftMargin: home.side; rightMargin: home.side; bottomMargin: Theme.px(12) }
        Column {
            anchors.bottom: parent.bottom
            width: Math.min(parent.width, Theme.px(760))
            spacing: Theme.px(8)
            Label {
                width: parent.width
                text: home.hero ? home.hero.name : Ui.shell ? Ui.shell.greeting(Theme.now) : ""
                display: true
                size: 50
                font.weight: Font.Bold
            }
            Label {
                width: parent.width
                visible: info.height > Theme.px(140)
                text: Catalog.error !== "" && Catalog.all.length === 0 ? Catalog.error
                    : home.hero ? qsTr("Last used %1").arg(Ui.shell.ago(home.hero.lastUsed, Theme.now))
                    : Theme.now.toLocaleDateString(Theme.locale, "dddd d. MMMM")
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                size: 17
                color: Theme.dim
            }
            Item { width: 1; height: Theme.px(4) }
            Row {
                spacing: Theme.px(14)
                Pill {
                    id: openButton
                    navId: "hero:open"
                    visible: home.hero !== null
                    primary: true
                    text: qsTr("Open")
                    onActivated: Ui.shell.launch(home.hero)
                }
                Pill {
                    navId: "hero:options"
                    visible: home.hero !== null
                    text: qsTr("Options")
                    onActivated: Ui.shell.appMenu(home.hero, false)
                }
                Pill {
                    id: storeButton
                    navId: "hero:store"
                    visible: home.hero === null
                    primary: true
                    text: qsTr("Browse the Store")
                    onActivated: Ui.shell.open("store")
                }
                Pill {
                    navId: "hero:picture"
                    visible: home.hero === null
                    text: qsTr("Adjust the picture")
                    onActivated: Ui.shell.open("settings", { page: "picture" })
                }
            }
        }
    }

    TvFlick {
        id: rows
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; bottomMargin: Theme.footer }
        // leave room for the navigation bar and at least the hero title and buttons
        height: Math.min(column.height, parent.height - Theme.footer - Theme.px(230))
        contentWidth: width
        contentHeight: column.height
        revealAbove: Theme.px(40)

        Column {
            id: column
            width: rows.width
            SectionHeader {
                x: home.side
                width: parent.width - home.side * 2
                title: qsTr("My apps")
                editable: true
                home: home
            }
            TvFlick {
                id: appRow
                width: parent.width
                height: apps.height + home.pad * 2
                contentWidth: apps.width + home.side * 2
                contentHeight: height
                revealMargin: home.side
                Row {
                    id: apps
                    x: home.side
                    y: home.pad
                    spacing: Theme.px(18)
                    Repeater {
                        model: Catalog.home
                        AppTile {
                            required property var modelData
                            app: modelData
                            navId: "home:" + modelData.id
                            moving: home.movingId === modelData.id
                            onActivated: home.activateTile(modelData, true)
                            onHeld: Ui.shell.appMenu(modelData, true)
                        }
                    }
                    ActionTile { navId: "add"; icon: "plus"; text: qsTr("Add"); onActivated: Ui.shell.open("store") }
                    ActionTile {
                        navId: "edit"
                        icon: home.editing ? "check" : "settings"
                        text: home.editing ? qsTr("Done") : qsTr("Edit")
                        selected: home.editing
                        onActivated: home.toggleEdit()
                    }
                }
            }
            SectionHeader {
                x: home.side
                width: parent.width - home.side * 2
                visible: home.recent.length > 0
                title: qsTr("Recently used")
            }
            TvFlick {
                id: recentRow
                width: parent.width
                visible: home.recent.length > 0
                height: cards.height + home.pad * 2
                contentWidth: cards.width + home.side * 2
                contentHeight: height
                revealMargin: home.side
                Row {
                    id: cards
                    x: home.side
                    y: home.pad
                    spacing: Theme.px(18)
                    Repeater {
                        model: home.recent
                        RecentCard {
                            required property var modelData
                            app: modelData
                            navId: "recent:" + modelData.id
                            width: Theme.px(220 * Theme.tileScale)
                            height: Theme.px(100 * Theme.tileScale)
                            onActivated: home.activateTile(modelData, false)
                            onHeld: Ui.shell.appMenu(modelData, false)
                        }
                    }
                }
            }
        }
    }
}
