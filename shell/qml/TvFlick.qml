// Flickable that scrolls the focused item into view.
import QtQuick

Flickable {
    id: flick
    readonly property bool isTvFlick: true
    property real revealMargin: Theme.px(24)
    property real revealAbove: revealMargin   // larger to keep section headings visible
    clip: true
    boundsBehavior: Flickable.StopAtBounds

    function target(pos, size, view, content, current, before) {
        var t = current
        if (pos - before < t)
            t = pos - before
        else if (pos + size + revealMargin > t + view)
            t = Math.min(pos - before, pos + size + revealMargin - view)
        return Math.max(0, Math.min(t, content - view))
    }
    function reveal(item) {
        var p = item.mapToItem(contentItem, 0, 0)
        var x = target(p.x, item.width, width, Math.max(contentWidth, width), xa.running ? xa.to : contentX, revealMargin)
        var y = target(p.y, item.height, height, Math.max(contentHeight, height), ya.running ? ya.to : contentY, revealAbove)
        if (Math.abs(x - contentX) > 0.5) { xa.stop(); xa.to = x; xa.start() }
        if (Math.abs(y - contentY) > 0.5) { ya.stop(); ya.to = y; ya.start() }
    }
    function settle() {
        xa.stop()
        ya.stop()
        contentX = Math.max(0, Math.min(contentX, contentWidth - width))
        contentY = Math.max(0, Math.min(contentY, contentHeight - height))
    }
    onWidthChanged: settle()
    onHeightChanged: settle()

    NumberAnimation { id: xa; target: flick; property: "contentX"; duration: Theme.motion(180); easing.type: Easing.OutCubic }
    NumberAnimation { id: ya; target: flick; property: "contentY"; duration: Theme.motion(180); easing.type: Easing.OutCubic }
}
