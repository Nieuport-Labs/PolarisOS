// Concept C "panel": a permanent side menu and a dense grid of applications.
import QtQuick

HomeBase {
    id: home
    property string section: "home"      // home | apps | games
    readonly property var recent: Ui.shell ? Ui.shell.recent : []
    readonly property var shown: section === "home" ? Catalog.home
        : Catalog.all.filter(function (a) { return section === "apps" ? a.installed || a.custom : a.category === "games" })
    columns: grid.columns
    defaultItem: {
        var count = repeater.count   // re-evaluate when tiles appear
        if (recent.length && section === "home" && cardRepeater.count)
            return cardRepeater.itemAt(0)
        return count ? repeater.itemAt(0) : sideHome
    }

    function showSection(name) {
        movingId = ""
        editing = false
        section = name
        content.settle()
        content.contentY = 0
    }

    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(0, 0, 0, 0.30)
    }

    Rectangle {
        id: sidebar
        readonly property bool navFallback: true
        readonly property Item navPreferred: home.section === "apps" ? sideApps : home.section === "games" ? sideGames : sideHome
        width: Theme.px(226)
        height: parent.height
        color: Qt.rgba(0.03, 0.035, 0.05, 0.80)

        Column {
            x: Theme.px(18)
            y: Theme.px(22)
            width: parent.width - Theme.px(36)
            spacing: Theme.px(5)
            Logo { x: Theme.px(14); size: 28 }
            Item { width: 1; height: Theme.px(8) }
            Label {
                x: Theme.px(14)
                text: Theme.now.toLocaleTimeString(Theme.locale, "H:mm")
                display: true
                size: 40
                font.weight: Font.Light
            }
            Label {
                x: Theme.px(14)
                width: parent.width - x
                text: Theme.now.toLocaleDateString(Theme.locale, "dddd d. M.")
                size: 13
                color: Theme.dim
            }
            Item { width: 1; height: Theme.px(8) }
            Pill {
                id: sideHome
                navId: "side:home"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: qsTr("Home"); icon: "home"; selected: home.section === "home"
                onActivated: home.showSection("home")
            }
            Pill {
                id: sideApps
                navId: "side:apps"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: qsTr("Apps"); icon: "apps"; selected: home.section === "apps"
                onActivated: home.showSection("apps")
            }
            Pill {
                id: sideGames
                navId: "side:games"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: qsTr("Games"); icon: "games"; selected: home.section === "games"
                onActivated: home.showSection("games")
            }
            Pill {
                navId: "nav:store"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: qsTr("Store"); icon: "store"
                onActivated: Ui.shell.open("store")
            }
            Pill {
                navId: "nav:running"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: Ui.shell && Ui.shell.openWindows.length ? qsTr("Running (%1)").arg(Ui.shell.openWindows.length) : qsTr("Running")
                icon: "windows"
                onActivated: Ui.shell.open("switcher")
            }
        }
        Column {
            x: Theme.px(18)
            anchors { bottom: parent.bottom; bottomMargin: Theme.footer }
            width: parent.width - Theme.px(36)
            spacing: Theme.px(5)
            Pill {
                navId: "nav:settings"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: qsTr("Settings"); icon: "settings"
                onActivated: Ui.shell.open("settings")
            }
            Pill {
                navId: "nav:power"; width: parent.width; alignLeft: true; flat: true; textSize: 16; pad: 14; radius: Theme.px(12)
                text: qsTr("Power"); icon: "power"
                onActivated: Ui.shell.powerMenu()
            }
        }
    }

    TvFlick {
        id: content
        readonly property real pad: Theme.px(30)
        anchors { left: sidebar.right; right: parent.right; top: parent.top; bottom: parent.bottom; bottomMargin: Theme.footer }
        contentWidth: width
        contentHeight: column.height + Theme.px(22) + Theme.px(16)
        revealAbove: Theme.px(64)

        Column {
            id: column
            x: content.pad
            y: Theme.px(22)
            width: content.width - content.pad * 2
            spacing: Theme.px(6)

            Column {
                width: parent.width
                visible: home.section === "home" && home.recent.length > 0
                SectionHeader { width: parent.width; title: qsTr("Recently used") }
                TvFlick {
                    id: cardRow
                    x: -content.pad
                    width: content.width
                    height: cards.height + Theme.px(28)
                    contentWidth: cards.width + content.pad * 2
                    contentHeight: height
                    revealMargin: content.pad
                    Row {
                        id: cards
                        x: content.pad
                        y: Theme.px(14)
                        spacing: Theme.px(18)
                        Repeater {
                            id: cardRepeater
                            model: home.recent
                            RecentCard {
                                required property var modelData
                                required property int index
                                app: modelData
                                navId: "recent:" + modelData.id
                                width: Theme.px(index === 0 ? 400 : 290)
                                height: Theme.px(196)
                                onActivated: home.activateTile(modelData, false)
                                onHeld: Ui.shell.appMenu(modelData, false)
                            }
                        }
                    }
                }
            }
            // nothing used yet: greet instead of inventing content
            Column {
                width: parent.width
                visible: home.section === "home" && home.recent.length === 0
                topPadding: Theme.px(34)
                bottomPadding: Theme.px(36)
                spacing: Theme.px(6)
                Label {
                    width: parent.width
                    text: Ui.shell ? Ui.shell.greeting(Theme.now) : ""
                    display: true
                    size: 52
                    font.weight: Font.Bold
                }
                Label {
                    width: parent.width
                    text: Catalog.error !== "" && Catalog.all.length === 0 ? Catalog.error
                                                                           : qsTr("What would you like to watch today?")
                    wrapMode: Text.WordWrap
                    size: 17
                    color: Theme.dim
                }
            }

            SectionHeader {
                width: parent.width
                title: home.section === "home" ? qsTr("My apps") : home.section === "apps" ? qsTr("Apps") : qsTr("Games")
                editable: home.section === "home"
                home: home
            }
            Grid {
                id: grid
                readonly property real minTile: Theme.px(166 * Theme.tileScale)
                readonly property real tileWidth: Math.floor((width - (columns - 1) * columnSpacing) / columns)
                width: parent.width
                topPadding: Theme.px(8)
                columns: Math.max(1, Math.floor((width + columnSpacing) / (minTile + columnSpacing)))
                columnSpacing: Theme.px(16)
                rowSpacing: Theme.px(18)
                Repeater {
                    id: repeater
                    model: home.shown
                    AppTile {
                        required property var modelData
                        app: modelData
                        navId: (home.section === "home" ? "home:" : "grid:") + modelData.id
                        width: grid.tileWidth
                        height: Math.round(grid.tileWidth * 0.52)
                        moving: home.movingId === modelData.id
                        onActivated: home.activateTile(modelData, home.section === "home")
                        onHeld: Ui.shell.appMenu(modelData, home.section === "home")
                    }
                }
                ActionTile {
                    navId: "add"
                    icon: "plus"
                    text: qsTr("Add")
                    width: grid.tileWidth
                    height: Math.round(grid.tileWidth * 0.52)
                    onActivated: Ui.shell.open("store")
                }
                ActionTile {
                    navId: "edit"
                    visible: home.section === "home"
                    icon: home.editing ? "check" : "settings"
                    text: home.editing ? qsTr("Done") : qsTr("Edit")
                    selected: home.editing
                    width: grid.tileWidth
                    height: Math.round(grid.tileWidth * 0.52)
                    onActivated: home.toggleEdit()
                }
            }
        }
    }
}
