// The home screen: a full screen hero with the top of the first row peeking at the bottom.
// Page 0 is the hero, each further page one row: continue watching, then applications.
import QtQuick

NavScope {
    id: home
    // lets nav.js tell this screen to show the focused item
    readonly property bool isTvFlick: true
    property int page: 0
    property int lastSection: 0
    property var memory: ({})            // section -> navId of the item left last
    property var heroItem: null          // continue watching title shown by the hero
    property bool editing: false
    property string movingId: ""

    readonly property var media: Ui.shell ? Ui.shell.media : []
    readonly property bool hasMedia: media.length > 0
    readonly property var recent: Ui.shell && Ui.shell.recent.length ? Ui.shell.recent[0] : null
    readonly property var shown: hasMedia ? currentItem() : null
    readonly property string mode: hasMedia ? "media" : recent ? "app" : "empty"
    readonly property var rows: hasMedia ? [continueRow, appsRow] : [appsRow]
    readonly property real side: Theme.px(56)
    readonly property real peek: Theme.px(52)
    // where the rows begin when a row page is shown, high enough for all of them if possible
    readonly property real rowsHeight: (hasMedia ? continueRow.height : 0) + appsRow.height + Theme.px(10)
    readonly property real rowsTop: Math.max(Theme.px(300), height - rowsHeight)

    defaultItem: primary

    function currentItem() {
        if (heroItem)
            for (var i = 0; i < media.length; ++i)
                if (media[i].id === heroItem.id)
                    return media[i]
        return media[0]
    }
    onHasMediaChanged: {
        if (!hasMedia) {
            heroItem = null
            lastSection = 0
            if (page > 1)
                page = 1
        }
        if (activeFocus)
            Qt.callLater(function () { home.restore() })
    }

    function reset() {
        editing = false
        movingId = ""
        lastNavId = ""
        lastItem = null
        trail = null
        memory = ({})
        heroItem = null
        lastSection = 0
        page = 0
        for (var i = 0; i < rows.length; ++i)
            rows[i].scrollTo(0)
    }
    function rowOf(item) {
        for (var p = item ? item.parent : null; p && p !== home; p = p.parent)
            if (p.isHomeRow === true)
                return p
        return null
    }
    // called for every item focused from the keyboard or by a click
    function reveal(item) {
        var row = rowOf(item)
        if (!row) {
            page = 0
            return
        }
        var section = rows.indexOf(row)
        if (section < 0)
            return
        row.reveal(item)
        lastSection = section
        page = section + 1
    }
    function noteCard(item) {
        var row = rowOf(item)
        if (!row)
            return
        var next = Object.assign({}, memory)
        next[row.objectName] = item.navId
        memory = next
        if (item.item !== undefined)
            heroItem = item.item
    }
    function focusSection(section) {
        var row = rows[section]
        if (!row)
            return false
        var list = row.focusables()
        if (!list.length)
            return false
        var wanted = memory[row.objectName]
        for (var i = 0; i < list.length; ++i)
            if (list[i].navId === wanted)
                return focusItem(list[i])
        return focusItem(list[0])
    }
    function focusHero() {
        page = 0
        return focusItem(primary)
    }
    // one page up or down (wheel, vertical drag, page marks)
    function showPage(n) {
        var to = Math.max(0, Math.min(rows.length, n))
        if (to === 0)
            focusHero()
        else
            focusSection(to - 1)
    }

    function startEdit() {
        editing = true
        if (Catalog.home.length)
            Qt.callLater(function () { home.focusNav("home:" + Catalog.home[0].id) })
    }
    function toggleEdit() {
        if (editing) {
            editing = false
            movingId = ""
        } else {
            startEdit()
        }
    }
    function startMove(id) {
        editing = true
        movingId = id
        Qt.callLater(function () { home.focusNav("home:" + id) })
    }
    function activateTile(app) {
        if (movingId !== "")
            movingId = ""
        else if (editing)
            Ui.shell.appMenu(app, true)
        else
            Ui.shell.launch(app)
    }

    arrowHandler: function (dir) {
        var current = Window.activeFocusItem
        if (movingId !== "") {
            if (dir === "left" || dir === "right") {
                var id = movingId
                lastNavId = "home:" + id
                Catalog.moveOnHome(id, dir === "left" ? -1 : 1)
                Qt.callLater(function () { home.focusNav("home:" + id) })
            }
            return true
        }
        var step = dir === "left" ? -1 : dir === "right" ? 1 : 0
        var head = top.items()
        var at = head.indexOf(current)
        if (at >= 0) {
            if (step !== 0 && head[at + step]) {
                focusItem(head[at + step])
                if (head[at + step] === top.menuButton)
                    Ui.shell.open("side")
            } else if (dir === "down") {
                focusHero()
            }
            return true
        }
        if (current === primary || current === secondary) {
            if (step !== 0)
                focusItem(step < 0 ? primary : secondary)
            else if (dir === "up")
                focusItem(top.homeButton)
            else
                focusSection(lastSection)
            return true
        }
        var row = rowOf(current)
        if (!row)
            return false
        var section = rows.indexOf(row)
        if (step !== 0) {
            var list = row.focusables()
            var next = list[list.indexOf(current) + step]
            if (next)
                focusItem(next)
        } else if (dir === "up") {
            if (section > 0)
                focusSection(section - 1)
            else
                focusHero()
        } else if (section + 1 < rows.length) {
            focusSection(section + 1)
        }
        return true
    }
    // Escape never leaves the home screen
    backHandler: function () {
        if (movingId !== "") {
            movingId = ""
        } else if (editing) {
            editing = false
        } else {
            trail = null
            reset()
            focusItem(primary)
        }
        return true
    }
    Binding { target: Media; property: "active"; value: home.visible }

    // ---- backdrop -------------------------------------------------------------------
    Item {
        id: back
        anchors { left: parent.left; right: parent.right; top: parent.top; bottom: parent.bottom
                  bottomMargin: home.page === 0 ? 0 : Theme.px(110) }
        Behavior on anchors.bottomMargin { NumberAnimation { duration: Theme.motion(320); easing.type: Easing.InOutQuad } }
        clip: true
        // the plain graphite theme is the background itself; other choices show their picture
        Loader {
            anchors.fill: parent
            active: Cfg.ui.wallpaperImage !== "" || Cfg.ui.wallpaper !== "graphite"
            sourceComponent: Component { Wallpaper {} }
        }
        Image { // soft colour of the last used application
            anchors.fill: parent
            visible: home.mode === "app" && Cfg.ui.wallpaperImage === ""
            asynchronous: true
            source: visible ? "image://polaris/glow/" + Theme.hex(home.recent.color) + "/" + Theme.hex(home.recent.textColor) : ""
            sourceSize: Qt.size(640, 360)
        }
        Image {
            id: picture
            anchors.fill: parent
            visible: home.mode === "media" && status === Image.Ready
            asynchronous: true
            fillMode: Image.PreserveAspectCrop
            sourceSize: Qt.size(Math.min(1920, Math.max(1, home.width)), Math.min(1080, Math.max(1, home.height)))
            source: home.mode === "media" && home.shown && home.shown.backdrop ? Host.fileUrl(home.shown.backdrop) : ""
        }
        Image { // without a picture from the server the title gets a colour of its own
            anchors.fill: parent
            visible: home.mode === "media" && home.shown && !home.shown.backdrop && Cfg.ui.wallpaperImage === ""
            asynchronous: true
            source: visible ? Host.pictureUrl(home.shown.id, 0, -1, "#000000") : ""
            sourceSize: Qt.size(480, 270)
            opacity: 0.75
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.03; color: Qt.rgba(0.043, 0.047, 0.055, 1) }
                GradientStop { position: 0.33; color: Qt.rgba(0.043, 0.047, 0.055, 0.78) }
                GradientStop { position: 0.68; color: Qt.rgba(0.043, 0.047, 0.055, 0) }
            }
        }
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                GradientStop { position: 0.0; color: Qt.rgba(0.043, 0.047, 0.055, 0.62) }
                GradientStop { position: 0.20; color: Qt.rgba(0.043, 0.047, 0.055, 0) }
                GradientStop { position: 0.48; color: Qt.rgba(0.043, 0.047, 0.055, 0) }
                GradientStop { position: 0.76; color: Qt.rgba(0.043, 0.047, 0.055, 0.55) }
                GradientStop { position: 0.99; color: Theme.night }
            }
        }
    }

    // ---- mouse and touch ------------------------------------------------------------
    DragHandler {
        id: drag
        target: null
        property var row: null
        property real from: 0
        property string axis: ""
        onActiveChanged: {
            if (active) {
                var p = centroid.scenePressPosition
                row = home.rowAt(home.mapFromItem(null, p.x, p.y))
                from = row ? row.flick.contentX : 0
                axis = ""
                Ui.dragging = true
                follow()
            } else {
                if (axis === "x" && row)
                    row.fling(centroid.velocity.x)
                row = null
                Ui.dragging = false
            }
        }
        onCentroidChanged: if (active) follow()
        function follow() {
            var dx = centroid.scenePosition.x - centroid.scenePressPosition.x
            var dy = centroid.scenePosition.y - centroid.scenePressPosition.y
            if (axis === "") {
                if (Math.max(Math.abs(dx), Math.abs(dy)) < Theme.px(8))
                    return
                axis = Math.abs(dx) > Math.abs(dy) ? "x" : "y"
            }
            if (axis === "x") {
                if (row)
                    row.dragTo(from - dx)
            } else if (axis === "y" && Math.abs(dy) > Theme.px(50)) {
                axis = "done"
                home.showPage(home.page + (dy < 0 ? 1 : -1))
            }
        }
    }
    function rowAt(point) {
        for (var i = 0; i < rows.length; ++i) {
            var p = rows[i].mapFromItem(home, point.x, point.y)
            if (p.y >= 0 && p.y < rows[i].height)
                return rows[i]
        }
        return null
    }
    MouseArea { // only takes the wheel; presses go to what is below
        anchors.fill: parent
        z: 5
        acceptedButtons: Qt.NoButton
        property double last: 0
        onWheel: function (wheel) {
            var row = home.rowAt(Qt.point(wheel.x, wheel.y))
            var dx = wheel.angleDelta.x, dy = wheel.angleDelta.y
            wheel.accepted = true
            if (row && (Math.abs(dx) > Math.abs(dy) || (wheel.modifiers & Qt.ShiftModifier))) {
                row.dragTo(row.flick.contentX - (dx !== 0 ? dx : dy) * Theme.u * 1.5)
                return
            }
            var now = Date.now()
            if (now - last < 350 || Math.abs(dy) < 4)
                return
            last = now
            home.showPage(home.page + (dy < 0 ? 1 : -1))
        }
    }

    TopBar {
        id: top
        x: Theme.px(44)
        y: Theme.px(22)
        width: parent.width - Theme.px(88)
        onMenuRequested: Ui.shell.open("side")
        onHomeRequested: home.backHandler()
    }

    // ---- hero -----------------------------------------------------------------------
    Item {
        id: hero
        x: home.side
        width: Math.min(Theme.px(560), parent.width - home.side * 2)
        anchors { top: top.bottom; topMargin: Theme.px(8); bottom: rowsArea.top; bottomMargin: Theme.px(26) }
        readonly property bool roomy: height > Theme.px(250)
        Column {
            anchors.bottom: parent.bottom
            width: parent.width
            spacing: Theme.px(9)
            Label {
                width: parent.width
                visible: hero.height > Theme.px(170)
                size: 13
                color: Theme.dim
                font.weight: Font.Medium
                text: home.mode === "media" && home.shown ? qsTr("Continue · %1").arg(home.shown.serverName || "")
                    : home.mode === "app" ? qsTr("Last used · %1").arg(Ui.shell.ago(home.recent.lastUsed, Theme.now))
                    : Theme.now.toLocaleDateString(Theme.locale, "dddd d. MMMM")
            }
            Label {
                objectName: "heroTitle"
                width: parent.width
                text: home.mode === "media" && home.shown ? home.shown.title || ""
                    : home.mode === "app" ? home.recent.name : Ui.shell ? Ui.shell.greeting(Theme.now) : ""
                display: true
                size: home.page === 0 && hero.roomy ? 56 : 40
                font.weight: Font.DemiBold
                font.letterSpacing: -Theme.px(1)
                fontSizeMode: Text.HorizontalFit
                minimumPixelSize: Theme.px(28)
            }
            Row {
                visible: home.mode === "media" && hero.height > Theme.px(140)
                spacing: Theme.px(16)
                Repeater {
                    model: home.mode === "media" && home.shown && Ui.shell ? Ui.shell.mediaFacts(home.shown) : []
                    Label {
                        required property var modelData
                        text: modelData
                        size: 14
                        color: "#c7cad0"
                        width: Math.min(implicitWidth, hero.width * 0.5)
                    }
                }
            }
            Label {
                objectName: "heroText"
                width: Math.min(parent.width, Theme.px(470))
                visible: text !== "" && hero.height > Theme.px(205)
                wrapMode: Text.WordWrap
                maximumLineCount: hero.roomy ? 3 : 2
                size: 14.5
                lineHeight: 1.2
                color: "#b6b9c0"
                text: home.mode === "media" && home.shown ? home.shown.description || ""
                    : Catalog.error !== "" && Catalog.all.length === 0 ? Catalog.error
                    : home.mode === "app" && Ui.shell ? Ui.shell.mediaHint() : ""
            }
            Item {
                visible: home.mode === "media" && hero.height > Theme.px(185)
                width: Theme.px(280)
                height: Theme.px(10)
                Rectangle {
                    y: Theme.px(3)
                    width: parent.width
                    height: Theme.px(4)
                    radius: height / 2
                    color: Qt.rgba(1, 1, 1, 0.18)
                    Rectangle {
                        width: parent.width * (home.mode === "media" && home.shown ? home.shown.progress || 0 : 0)
                        height: parent.height
                        radius: height / 2
                        color: Theme.accent
                    }
                }
            }
            Row {
                topPadding: Theme.px(4)
                spacing: Theme.px(10)
                Pill {
                    id: primary
                    navId: "hero:open"
                    primary: true
                    radius: Theme.px(16)
                    pad: 24
                    iconSize: 17
                    icon: home.mode === "empty" ? "store" : "play"
                    text: home.mode === "media" ? qsTr("Resume") : home.mode === "app" ? qsTr("Open") : qsTr("Browse the Store")
                    onActivated: {
                        if (home.mode === "media")
                            Ui.shell.play(home.shown)
                        else if (home.mode === "app")
                            Ui.shell.launch(home.recent)
                        else
                            Ui.shell.open("store")
                    }
                }
                Pill {
                    id: secondary
                    navId: "hero:more"
                    radius: Theme.px(16)
                    pad: 24
                    readonly property bool offerServer: home.mode === "app" && Media.installed && Media.states.length === 0
                    text: home.mode === "media" ? qsTr("Details")
                        : offerServer ? qsTr("Connect a server")
                        : home.mode === "app" ? qsTr("Options") : qsTr("Adjust the picture")
                    onActivated: {
                        if (home.mode === "media")
                            Ui.shell.open("mediadetails", { item: home.shown })
                        else if (offerServer)
                            Ui.shell.open("settings", { page: "media" })
                        else if (home.mode === "app")
                            Ui.shell.appMenu(home.recent, false)
                        else
                            Ui.shell.open("settings", { page: "picture" })
                    }
                }
            }
        }
    }

    // ---- rows -----------------------------------------------------------------------
    Item {
        id: rowsArea
        objectName: "rowsArea"
        width: parent.width
        y: home.page === 0 ? home.height - home.peek : home.rowsTop
        height: home.height - home.rowsTop
        Behavior on y { NumberAnimation { duration: Theme.motion(320); easing.type: Easing.InOutQuad } }

        Column {
            id: track
            width: parent.width
            // on screens too low for all rows the focused one moves up into view
            y: home.page < 1 ? 0 : -Math.max(0, Math.min(home.rowBottom(home.page - 1) - rowsArea.height,
                                                         home.rowTop(home.page - 1)))
            Behavior on y { NumberAnimation { duration: Theme.motion(220); easing.type: Easing.OutCubic } }

            HomeRow {
                id: continueRow
                objectName: "continueRow"
                width: parent.width
                visible: home.hasMedia
                title: qsTr("Continue watching")
                Repeater {
                    model: home.media
                    ContinueCard {
                        required property var modelData
                        item: modelData
                        navId: "show:" + modelData.id
                        onActiveFocusChanged: if (activeFocus) home.noteCard(this)
                        onActivated: {
                            home.reveal(this)
                            Ui.shell.play(modelData)
                        }
                    }
                }
            }
            HomeRow {
                id: appsRow
                objectName: "appsRow"
                width: parent.width
                title: home.editing ? (home.movingId !== "" ? qsTr("Move with the arrows, confirm with OK")
                                                            : qsTr("Choose the application to change"))
                                    : qsTr("Apps")
                highlightTitle: home.editing
                Repeater {
                    model: Catalog.home
                    AppTile {
                        required property var modelData
                        app: modelData
                        navId: "home:" + modelData.id
                        moving: home.movingId === modelData.id
                        onActiveFocusChanged: if (activeFocus) home.noteCard(this)
                        onActivated: home.activateTile(modelData)
                        onHeld: Ui.shell.appMenu(modelData, true)
                    }
                }
                ActionTile {
                    navId: "add"; icon: "plus"; text: qsTr("Add")
                    onActiveFocusChanged: if (activeFocus) home.noteCard(this)
                    onActivated: Ui.shell.open("store")
                }
                ActionTile {
                    navId: "edit"
                    icon: home.editing ? "check" : "settings"
                    text: home.editing ? qsTr("Done") : qsTr("Edit")
                    selected: home.editing
                    onActiveFocusChanged: if (activeFocus) home.noteCard(this)
                    onActivated: home.toggleEdit()
                }
            }
        }
    }
    function rowTop(section) { return section > 0 && hasMedia ? continueRow.height : 0 }
    function rowBottom(section) { return rowTop(section) + (rows[section] ? rows[section].height : 0) }

    PageDots {
        anchors { right: parent.right; rightMargin: Theme.px(20); verticalCenter: parent.verticalCenter }
        count: home.rows.length + 1
        current: home.page
        onChosen: function (index) { home.showPage(index) }
    }
}
