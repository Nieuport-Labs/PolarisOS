// Large card of a recently used application.
import QtQuick

Focusable {
    id: card
    property var app: ({})
    holdable: true
    focusScale: 1.04
    width: Theme.px(220)
    height: Theme.px(104)

    Image {
        anchors.fill: parent
        // rendered at exactly this size, including the rounded corners
        source: card.width > 1 && card.height > 1
                ? "image://polaris/card/" + Theme.hex(card.app.color || "#2a2f3b") + "/"
                  + Theme.hex(card.app.textColor || "#ffffff") + "/" + Math.round(card.radius) : ""
        sourceSize: Qt.size(Math.round(card.width), Math.round(card.height))
    }
    Column {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: Theme.px(11) }
        Label { width: parent.width; text: card.app.name || ""; size: 16; font.weight: Font.Bold }
        Label {
            width: parent.width
            text: Ui.shell ? Ui.shell.ago(card.app.lastUsed, Theme.now) : ""
            size: 12
            color: "#d5dae6"
        }
    }
}
