// Base of everything that can be selected with the remote or the mouse.
import QtQuick

Item {
    id: root
    readonly property bool tvFocusable: true
    property string navId: ""
    property bool navEnabled: true
    property bool holdable: false        // long OK / right click emits held()
    property bool spaceActivates: true
    property bool enterActivates: true
    property real radius: Theme.px(18)
    property real focusScale: 1.06
    property bool ring: true             // white ring around the focused item
    default property alias content: body.data
    signal activated()
    signal held()

    z: activeFocus ? 3 : 0
    opacity: navEnabled ? 1 : 0.45

    function trigger() { if (navEnabled) activated() }

    onActiveFocusChanged: {
        if (activeFocus) {
            var p = parent
            while (p && p.isNavScope !== true)
                p = p.parent
            if (p)
                p.noteFocus(root)
        } else {
            holdTimer.stop()
            holdTimer.armed = false
        }
    }

    Item {
        anchors.fill: parent
        scale: root.activeFocus ? root.focusScale : 1
        Behavior on scale { NumberAnimation { duration: Theme.motion(130); easing.type: Easing.OutCubic } }

        Item { id: body; anchors.fill: parent }
        Rectangle { // dark gap, then the white ring of the design
            visible: root.ring && root.activeFocus
            anchors.fill: parent
            anchors.margins: -Theme.px(3)
            radius: root.radius + Theme.px(3)
            color: "transparent"
            border.width: Theme.px(3)
            border.color: Theme.ink
            antialiasing: true
        }
        Rectangle {
            visible: root.ring && root.activeFocus
            anchors.fill: parent
            anchors.margins: -Theme.px(6)
            radius: root.radius + Theme.px(6)
            color: "transparent"
            border.width: Theme.px(3)
            border.color: Theme.light
            antialiasing: true
        }
    }

    Timer {
        id: holdTimer
        property bool armed: false
        interval: 600
        onTriggered: {
            armed = false
            root.held()
        }
    }
    Keys.onPressed: function (event) {
        var enter = event.key === Qt.Key_Return || event.key === Qt.Key_Enter
        if (!(enter && enterActivates) && !(event.key === Qt.Key_Space && spaceActivates))
            return
        event.accepted = true
        if (event.isAutoRepeat)
            return
        if (holdable) {
            holdTimer.armed = true
            holdTimer.restart()
        } else {
            trigger()
        }
    }
    Keys.onReleased: function (event) {
        if (event.isAutoRepeat || !holdTimer.armed)
            return
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
            event.accepted = true
            holdTimer.stop()
            holdTimer.armed = false
            trigger()
        }
    }
    MouseArea {
        anchors.fill: parent
        z: 10
        enabled: root.navEnabled
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        // only real pointer movement selects: Qt also reports a position when the item
        // slides or appears under a pointer that lies still
        onPositionChanged: if (PointerState.moving && !root.activeFocus && !Ui.dragging) root.forceActiveFocus()
        onClicked: function (mouse) {
            root.forceActiveFocus()
            if (mouse.button === Qt.RightButton)
                root.held()
            else
                root.trigger()
        }
        onPressAndHold: function (mouse) {
            if (root.holdable) {
                root.forceActiveFocus()
                root.held()
            } else {
                mouse.accepted = false // a slow click still counts as a click
            }
        }
    }
}
