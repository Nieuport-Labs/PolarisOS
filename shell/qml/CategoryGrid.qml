// Applications grouped by category, optionally with a status line under each tile.
import QtQuick

TvFlick {
    id: view
    property var apps: []
    property bool showStatus: false
    property real side: Theme.px(56)
    readonly property real gap: Theme.px(18)
    readonly property real minTile: Theme.px(176 * Theme.tileScale)
    readonly property real inner: width - side * 2
    readonly property int columns: Math.max(1, Math.floor((inner + gap) / (minTile + gap)))
    readonly property real tileWidth: Math.floor((inner - (columns - 1) * gap) / columns)
    readonly property var groups: {
        var order = ["video", "music", "games", "tools", "custom"]
        var out = []
        order.forEach(function (c) {
            var list = view.apps.filter(function (a) {
                return a.category === c || (c === "custom" && order.indexOf(a.category) < 0)
            })
            if (list.length)
                out.push({ category: c, apps: list })
        })
        return out
    }
    signal picked(var app)
    signal options(var app)

    function categoryName(c) {
        return c === "video" ? qsTr("Video") : c === "music" ? qsTr("Music") : c === "games" ? qsTr("Games")
             : c === "tools" ? qsTr("Tools") : qsTr("My own")
    }

    contentWidth: width
    contentHeight: column.height + Theme.px(12)
    revealAbove: Theme.px(52)

    Column {
        id: column
        x: view.side
        width: view.inner
        spacing: Theme.px(4)
        Repeater {
            model: view.groups
            Column {
                id: group
                required property var modelData
                width: column.width
                spacing: Theme.px(4)
                Label {
                    text: view.categoryName(group.modelData.category)
                    display: true
                    size: 17
                    font.weight: Font.DemiBold
                    height: Theme.px(34)
                }
                Grid {
                    columns: view.columns
                    columnSpacing: view.gap
                    rowSpacing: Theme.px(14)
                    topPadding: Theme.px(8)
                    bottomPadding: Theme.px(8)
                    Repeater {
                        model: group.modelData.apps
                        Column {
                            id: cell
                            required property var modelData
                            spacing: Theme.px(10)
                            z: tile.activeFocus ? 2 : 0
                            AppTile {
                                id: tile
                                app: cell.modelData
                                navId: "grid:" + cell.modelData.id
                                width: view.tileWidth
                                height: Math.round(view.tileWidth * 0.52)
                                onActivated: view.picked(cell.modelData)
                                onHeld: view.options(cell.modelData)
                            }
                            Label {
                                visible: view.showStatus
                                width: view.tileWidth
                                horizontalAlignment: Text.AlignHCenter
                                size: 12
                                color: Theme.dim
                                text: {
                                    var home = Catalog.home   // refresh when the home screen changes
                                    if (Catalog.busy.indexOf(cell.modelData.id) >= 0) {
                                        var percent = Catalog.progress[cell.modelData.id]
                                        return percent === undefined ? qsTr("Working…") : qsTr("Installing %1 %").arg(percent)
                                    }
                                    if (!cell.modelData.installed)
                                        return qsTr("Not installed")
                                    return Catalog.isOnHome(cell.modelData.id) ? "✓ " + qsTr("On home screen") : qsTr("Available")
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
