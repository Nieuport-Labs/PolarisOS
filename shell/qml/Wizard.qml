// Guided picture setup: one edge after another, then confirm or automatically revert.
import QtQuick

NavScope {
    id: wizard
    anchors.fill: parent
    opaque: true
    property int step: 0                 // 0 intro, 1-4 edges, 5 confirm
    property var original: ({})
    property bool kept: false
    property int seconds: 15
    readonly property var sides: ["top", "right", "bottom", "left"]
    readonly property string side: step >= 1 && step <= 4 ? sides[step - 1] : ""
    defaultItem: step === 5 ? keep : next

    function sideName(s) {
        return s === "top" ? qsTr("Top edge") : s === "right" ? qsTr("Right edge")
             : s === "bottom" ? qsTr("Bottom edge") : qsTr("Left edge")
    }
    function go(to) {
        step = to
        Picture.setCalibration(to < 5)
        Qt.callLater(function () { wizard.focusDefault() })
    }

    // arrows move the edge itself: towards the middle by 4 px, the other axis by 1 px
    arrowHandler: function (dir) {
        if (side === "")
            return false
        var inward = ({ top: "down", bottom: "up", left: "right", right: "left" })[side]
        var outward = ({ top: "up", bottom: "down", left: "left", right: "right" })[side]
        var delta
        if (dir === inward)
            delta = 4
        else if (dir === outward)
            delta = -4
        else
            delta = dir === "right" || dir === "up" ? 1 : -1
        Picture.adjust(side, delta)
        return true
    }

    Component.onCompleted: {
        original = JSON.parse(JSON.stringify(Picture.overscan))
        Picture.setCalibration(step < 5)
    }
    Component.onDestruction: {
        if (!kept)
            Picture.restore(original)
        Picture.setCalibration(false)
    }

    Timer {
        interval: 1000
        repeat: true
        running: wizard.step === 5
        onTriggered: {
            if (--wizard.seconds <= 0)
                wizard.closeRequested()
        }
    }

    Rectangle { anchors.fill: parent; color: Qt.rgba(0.043, 0.047, 0.055, 0.9) }
    MouseArea { anchors.fill: parent }

    Column {
        anchors.centerIn: parent
        width: Math.min(Theme.px(720), parent.width - Theme.px(80))
        spacing: Theme.px(14)
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            display: true
            size: 34
            font.weight: Font.Bold
            text: wizard.step === 0 ? qsTr("Fit the picture to your TV")
                : wizard.step === 5 ? qsTr("Keep this picture?") : wizard.sideName(wizard.side)
        }
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: Theme.dim
            size: 17
            text: {
                if (wizard.step === 0)
                    return qsTr("A frame with arrows in the corners marks the edge of the picture. Move each side until you can see the whole frame.")
                if (wizard.step === 5)
                    return qsTr("The previous settings return in %1 s.").arg(wizard.seconds)
                var inward = wizard.side === "top" ? "↓" : wizard.side === "bottom" ? "↑" : wizard.side === "left" ? "→" : "←"
                var outward = wizard.side === "top" ? "↑" : wizard.side === "bottom" ? "↓" : wizard.side === "left" ? "←" : "→"
                var fine = wizard.side === "top" || wizard.side === "bottom" ? "← →" : "↓ ↑"
                return qsTr("Press %1 until the edge is fully visible, %2 to move it back. %3 adjusts by single pixels.")
                       .arg(inward).arg(outward).arg(fine)
            }
        }
        Label {
            visible: wizard.side !== ""
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            display: true
            size: 60
            font.weight: Font.Light
            text: wizard.side !== "" ? Picture.overscan[wizard.side] + " px" : ""
        }
        Label {
            visible: !Comp.connected && wizard.step < 5
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            color: Theme.warn
            size: 14
            text: qsTr("The Polaris compositor is not running, so the pattern cannot be shown.")
        }
        Item { width: 1; height: Theme.px(6) }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.px(14)
            Pill {
                navId: "wizard:cancel"
                visible: wizard.step < 5
                text: qsTr("Cancel")
                onActivated: wizard.closeRequested()
            }
            Pill {
                navId: "wizard:previous"
                visible: wizard.step > 1 && wizard.step < 5
                text: qsTr("Previous")
                onActivated: wizard.go(wizard.step - 1)
            }
            Pill {
                id: next
                navId: "wizard:next"
                visible: wizard.step < 5
                primary: true
                text: wizard.step === 0 ? qsTr("Start") : qsTr("Next")
                onActivated: wizard.go(wizard.step + 1)
            }
            Pill {
                navId: "wizard:revert"
                visible: wizard.step === 5
                text: qsTr("Revert")
                onActivated: wizard.closeRequested()
            }
            Pill {
                id: keep
                navId: "wizard:keep"
                visible: wizard.step === 5
                primary: true
                text: qsTr("Keep")
                onActivated: {
                    wizard.kept = true
                    wizard.closeRequested()
                }
            }
        }
    }
}
