// Logo, credit and system information; short enough to be visible without scrolling.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("About")

    Item { width: 1; height: Theme.px(4) }
    Logo { x: Theme.px(4); size: 54 }
    Item { width: 1; height: Theme.px(2) }
    Credit { size: 24 }
    Item { width: 1; height: Theme.px(4) }
    Rectangle {
        width: parent.width
        height: table.height + Theme.px(24)
        radius: Theme.px(14)
        color: Theme.card
        Column {
            id: table
            x: Theme.px(18)
            y: Theme.px(12)
            width: parent.width - Theme.px(36)
            spacing: Theme.px(7)
            Repeater {
                model: [{ label: qsTr("Version"), value: Host.version }].concat(Sys.about()).concat([
                    { label: qsTr("Compositor"), value: Comp.connected ? qsTr("connected") : qsTr("not running") },
                    { label: qsTr("Settings file"), value: Cfg.path }
                ])
                Item {
                    required property var modelData
                    width: table.width
                    height: Theme.px(24)
                    Label { text: parent.modelData.label || ""; size: 14; color: Theme.dim; width: Theme.px(170); height: parent.height }
                    Label {
                        x: Theme.px(180)
                        width: parent.width - x
                        height: parent.height
                        text: parent.modelData.value || ""
                        size: 14
                        elide: Text.ElideMiddle
                    }
                }
            }
        }
    }
}
