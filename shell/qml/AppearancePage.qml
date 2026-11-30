import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Appearance")

    ChoiceRow {
        navId: "layout"
        label: qsTr("Home screen layout")
        options: [{ value: "kino", label: qsTr("Cinema") }, { value: "panel", label: qsTr("Panel") }]
        current: Cfg.ui.layout
        onChosen: function (v) { Cfg.set("ui.layout", v) }
    }
    SwatchRow {
        navId: "accent"
        label: qsTr("Accent colour")
        colors: ["#4f8cff", "#2fd3a8", "#ffb020", "#ff5d7a", "#b48cff"]
        current: Cfg.ui.accent
        custom: true
        onChosen: function (c) { Cfg.set("ui.accent", c) }
    }
    ChoiceRow {
        navId: "tiles"
        label: qsTr("Tile size")
        options: [{ value: "small", label: qsTr("Small") }, { value: "medium", label: qsTr("Medium") }, { value: "large", label: qsTr("Large") }]
        current: Cfg.ui.tileSize
        onChosen: function (v) { Cfg.set("ui.tileSize", v) }
    }
    Notice { text: qsTr("Wallpaper") }
    Row {
        id: thumbs
        readonly property real thumbWidth: Math.floor((page.width - spacing * 2 - Theme.px(8)) / 3)
        x: Theme.px(4)
        spacing: Theme.px(16)
        topPadding: Theme.px(4)
        bottomPadding: Theme.px(6)
        Repeater {
            model: [{ id: "midnight", name: qsTr("Midnight") }, { id: "lagoon", name: qsTr("Lagoon") }, { id: "graphite", name: qsTr("Graphite") }]
            Focusable {
                id: thumb
                required property var modelData
                readonly property bool selected: Cfg.ui.wallpaperImage === "" && Cfg.ui.wallpaper === modelData.id
                navId: "wallpaper:" + modelData.id
                width: Math.min(thumbs.thumbWidth, Theme.px(220))
                height: Math.round(width * 9 / 16)
                radius: Theme.px(6)
                focusScale: 1.05
                onActivated: {
                    Cfg.set("ui.wallpaperImage", "")
                    Cfg.set("ui.wallpaper", modelData.id)
                }
                Image {
                    anchors.fill: parent
                    sourceSize: Qt.size(320, 180)
                    source: "image://polaris/wall/" + thumb.modelData.id
                }
                Rectangle {
                    anchors { left: parent.left; bottom: parent.bottom; margins: Theme.px(6) }
                    width: name.implicitWidth + Theme.px(16)
                    height: Theme.px(24)
                    radius: height / 2
                    color: thumb.selected ? Theme.accent : Qt.rgba(0, 0, 0, 0.6)
                    Label {
                        id: name
                        anchors.centerIn: parent
                        text: (thumb.selected ? "✓ " : "") + thumb.modelData.name
                        size: 12
                        font.weight: Font.Bold
                        color: thumb.selected ? Theme.onAccent : Theme.text
                    }
                }
            }
        }
    }
    ActionRow {
        navId: "wallpaper:custom"
        label: qsTr("Your own picture")
        value: Cfg.ui.wallpaperImage !== "" ? Cfg.ui.wallpaperImage.split("/").pop() : qsTr("choose")
        onActivated: Ui.shell.open("picker")
    }
    ActionRow {
        navId: "wallpaper:clear"
        visible: Cfg.ui.wallpaperImage !== ""
        label: qsTr("Remove your picture")
        onActivated: Cfg.set("ui.wallpaperImage", "")
    }
    ActionRow {
        navId: "appearance:edit"
        icon: "apps"
        label: qsTr("Arrange the home screen")
        description: qsTr("Tip: holding OK on a tile offers the same actions.")
        onActivated: Ui.shell.editHome()
    }
}
