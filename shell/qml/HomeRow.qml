// A titled horizontal row of the home screen; scrolled by focus, dragging or the wheel.
import QtQuick

Item {
    id: row
    readonly property bool isHomeRow: true
    property string title
    property bool highlightTitle: false
    property alias flick: flick
    property alias cards: content
    default property alias items: content.data
    readonly property real side: Theme.px(56)
    readonly property real pad: Theme.px(12)
    readonly property real maxScroll: Math.max(0, flick.contentWidth - flick.width)
    height: heading.height + content.height + pad * 2

    // the focusable items from left to right (their order; positions may not be laid out yet)
    function focusables() {
        var out = []
        for (var i = 0; i < content.children.length; ++i) {
            var c = content.children[i]
            if (c.tvFocusable === true && c.visible)
                out.push(c)
        }
        return out
    }
    function scrollTo(x) {
        flick.cancelFlick()
        var to = Math.max(0, Math.min(x, maxScroll))
        if (Math.abs(to - flick.contentX) < 0.5)
            return
        anim.stop()
        anim.to = to
        anim.start()
    }
    function dragTo(x) {
        anim.stop()
        flick.cancelFlick()
        flick.contentX = Math.max(0, Math.min(x, maxScroll))
    }
    function fling(velocity) {
        anim.stop()
        flick.flick(velocity, 0)
    }
    // keep the item in view; further right than its resting place it pulls the row along
    function reveal(item) {
        var x = item.mapToItem(content, 0, 0).x
        var to = Math.max(0, x - Theme.px(340))
        to = Math.max(to, x + item.width + side * 1.5 - flick.width)
        scrollTo(Math.min(to, x))
    }
    function settle() {
        anim.stop()
        flick.contentX = Math.max(0, Math.min(flick.contentX, maxScroll))
    }
    onWidthChanged: settle()
    onMaxScrollChanged: if (flick.contentX > maxScroll) settle()

    Label {
        id: heading
        x: row.side
        width: parent.width - row.side * 2
        height: Theme.px(22)
        text: row.title
        color: row.highlightTitle ? Theme.accent : "#d6d8dd"
        size: 14
        font.weight: Font.DemiBold
    }
    Flickable {
        id: flick
        y: heading.height
        width: parent.width
        height: content.height + row.pad * 2
        contentWidth: content.width + row.side * 2
        contentHeight: height
        interactive: false             // the home screen handles dragging itself
        boundsBehavior: Flickable.StopAtBounds
        Row {
            id: content
            x: row.side
            y: row.pad
            spacing: Theme.px(18)
        }
    }
    EdgeFade {
        anchors { left: parent.left; top: flick.top; bottom: flick.bottom }
        width: Theme.px(150)
        source: flick
        shown: flick.contentX > 1
    }
    NumberAnimation { id: anim; target: flick; property: "contentX"; duration: Theme.motion(220); easing.type: Easing.OutCubic }
}
