// Everything known about an unfinished title, and the button to resume it.
import QtQuick

Dialog {
    id: dialog
    property var item: ({})
    title: item.title || ""
    cardWidth: 620
    defaultItem: resume

    Row {
        spacing: Theme.px(16)
        Repeater {
            model: Ui.shell ? Ui.shell.mediaFacts(dialog.item) : []
            Label {
                required property var modelData
                text: modelData
                size: 14
                color: "#c7cad0"
                width: Math.min(implicitWidth, Theme.px(250))
            }
        }
    }
    Label {
        visible: text !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        maximumLineCount: 12
        color: Theme.dim
        size: 14.5
        text: dialog.item.description || ""
    }
    Label {
        width: parent.width
        wrapMode: Text.WordWrap
        color: Theme.dim
        size: 13
        text: qsTr("From %1. The web player opens on the page of this title; press play there.").arg(dialog.item.serverName || "")
              + (dialog.item.stale ? " " + qsTr("The server did not answer last time, so this may be out of date.") : "")
    }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(12)
        Pill { navId: "media:close"; text: qsTr("Close"); onActivated: dialog.closeRequested() }
        Pill {
            id: resume
            navId: "media:resume"
            primary: true
            icon: "play"
            iconSize: 17
            text: qsTr("Resume")
            onActivated: {
                var item = dialog.item
                Ui.shell.close(dialog)
                Ui.shell.play(item)
            }
        }
    }
}
