import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Appearance")

    SwatchRow {
        navId: "accent"
        label: qsTr("Accent colour")
        colors: ["#4f8cff", "#2fd3a8", "#ffb020", "#ff5d7a", "#b48cff"]
        current: Cfg.ui.accent
        custom: true
        onChosen: function (c) { Cfg.set("ui.accent", c) }
    }
    ChoiceRow {
        navId: "theme"
        label: qsTr("Mode")
        options: [{ value: "dark", label: qsTr("Dark") }, { value: "light", label: qsTr("Light") }]
        current: Cfg.ui.theme
        onChosen: function (v) { Cfg.set("ui.theme", v) }
    }
    ChoiceRow {
        navId: "scale"
        label: qsTr("Interface size")
        options: [{ value: "small", label: qsTr("Small") }, { value: "medium", label: qsTr("Medium") },
                  { value: "large", label: qsTr("Large") }, { value: "huge", label: qsTr("Very large") }]
        current: Cfg.ui.scale
        onChosen: function (v) { Cfg.set("ui.scale", v) }
    }
    ChoiceRow {
        navId: "performance"
        label: qsTr("Performance")
        options: [{ value: "full", label: qsTr("Full") }, { value: "balanced", label: qsTr("Balanced") },
                  { value: "lite", label: qsTr("Lite") }]
        current: Cfg.ui.performance
        onChosen: function (v) { Cfg.set("ui.performance", v) }
    }
    ChoiceRow {
        navId: "tiles"
        label: qsTr("Tile size")
        options: [{ value: "small", label: qsTr("Small") }, { value: "medium", label: qsTr("Medium") }, { value: "large", label: qsTr("Large") }]
        current: Cfg.ui.tileSize
        onChosen: function (v) { Cfg.set("ui.tileSize", v) }
    }
    Notice { text: qsTr("Wallpaper (shown behind the home screen when there is no picture of a title)") }
    Row {
        id: thumbs
        readonly property real thumbWidth: Math.floor((page.width - spacing * 2 - Theme.px(8)) / 3)
        x: Theme.px(4)
        spacing: Theme.px(16)
        topPadding: Theme.px(4)
        bottomPadding: Theme.px(6)
        Repeater {
            model: [{ id: "graphite", name: qsTr("Graphite") }, { id: "midnight", name: qsTr("Midnight") }, { id: "lagoon", name: qsTr("Lagoon") }]
            Focusable {
                id: thumb
                required property var modelData
                readonly property bool selected: Cfg.ui.wallpaperImage === "" && Cfg.ui.wallpaper === modelData.id
                navId: "wallpaper:" + modelData.id
                width: Math.min(thumbs.thumbWidth, Theme.px(220))
                height: Math.round(width * 9 / 16)
                radius: Theme.px(12)
                focusScale: 1.05
                onActivated: {
                    Cfg.set("ui.wallpaperImage", "")
                    Cfg.set("ui.wallpaper", modelData.id)
                }
                Image {
                    anchors.fill: parent
                    sourceSize: Qt.size(Math.max(1, Math.round(width)), Math.max(1, Math.round(height)))
                    source: width > 1 ? "image://polaris/wall/" + thumb.modelData.id + "/" + Math.round(thumb.radius) : ""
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
                        color: thumb.selected ? Theme.onAccent : "#f2f3f5" // on a dark chip in both modes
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
}
