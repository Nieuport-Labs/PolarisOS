// A screen or dialog: arrows move the focus spatially inside it, Escape goes back.
import QtQuick
import "nav.js" as Nav

FocusScope {
    id: scope
    readonly property bool isNavScope: true
    property bool opaque: false          // hides everything below
    property bool ownsCredit: false      // shows the credit itself
    property Item defaultItem: null
    property var arrowHandler: null      // function(dir) -> true when handled
    property var backHandler: null       // function() -> true when handled
    property var keyHandler: null        // function(event) -> true when handled
    property Item lastItem: null
    property string lastNavId: ""
    property var trail: null             // last spatial move, so the opposite arrow returns
    signal closeRequested()

    function items() { return Nav.collect(scope, [], null).map(function (e) { return e.item }) }
    function find(navId) {
        var all = items()
        for (var i = 0; i < all.length; ++i)
            if (all[i].navId === navId)
                return all[i]
        return null
    }
    function noteFocus(item) {
        lastItem = item
        lastNavId = item.navId
    }
    function focusItem(item) {
        if (!item)
            return false
        item.forceActiveFocus()
        Nav.reveal(item)
        return true
    }
    function focusNav(navId) { return focusItem(find(navId)) }
    function focusDefault() {
        var all = items()
        if (defaultItem && all.indexOf(defaultItem) >= 0)
            return focusItem(defaultItem)
        if (all.length)
            return focusItem(all[0])
        scope.forceActiveFocus()
        return false
    }
    // put the focus back where it was, even if the item was rebuilt meanwhile
    function restore() {
        if (lastNavId !== "") {
            var same = find(lastNavId)
            if (same)
                return focusItem(same)
        }
        if (lastItem && items().indexOf(lastItem) >= 0)
            return focusItem(lastItem)
        return focusDefault()
    }
    function move(dir) {
        var current = Window.activeFocusItem
        if (!current || items().indexOf(current) < 0) {
            restore()
            return
        }
        var opposite = { left: "right", right: "left", up: "down", down: "up" }
        var target = null
        if (trail && trail.to === current && trail.dir === opposite[dir] && items().indexOf(trail.from) >= 0)
            target = trail.from
        else
            target = Nav.next(scope, current, dir)
        if (target) {
            trail = { from: current, to: target, dir: dir }
            focusItem(target)
        }
    }

    Keys.onPressed: function (event) {
        if (keyHandler && keyHandler(event)) {
            event.accepted = true
            return
        }
        var dir = event.key === Qt.Key_Left ? "left" : event.key === Qt.Key_Right ? "right"
                : event.key === Qt.Key_Up ? "up" : event.key === Qt.Key_Down ? "down" : ""
        if (dir !== "") {
            if (!(arrowHandler && arrowHandler(dir)))
                move(dir)
            event.accepted = true
        } else if (event.key === Qt.Key_Escape || event.key === Qt.Key_Back) {
            if (!event.isAutoRepeat && !(backHandler && backHandler()))
                closeRequested()
            event.accepted = true
        } else if (event.key === Qt.Key_Menu) {
            Ui.shell.toggleQuick()
            event.accepted = true
        } else if (event.key === Qt.Key_HomePage) {
            Ui.shell.goHome()
            event.accepted = true
        }
    }
}
