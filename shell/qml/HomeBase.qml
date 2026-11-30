// Behaviour shared by both home layouts: launching, editing and reordering.
import QtQuick

NavScope {
    id: base
    property bool editing: false
    property string movingId: ""
    property int columns: 1              // grid width, for moving tiles up and down

    function reset() {
        editing = false
        movingId = ""
        lastNavId = ""
        lastItem = null
        trail = null
    }
    function startEdit() {
        editing = true
        if (Catalog.home.length)
            Qt.callLater(function () { base.focusNav("home:" + Catalog.home[0].id) })
    }
    function toggleEdit() {
        if (editing) {
            editing = false
            movingId = ""
        } else {
            startEdit()
        }
    }
    function startMove(id) {
        editing = true
        movingId = id
        Qt.callLater(function () { base.focusNav("home:" + id) })
    }
    function activateTile(app, onHomeRow) {
        if (movingId !== "")
            movingId = ""
        else if (editing && onHomeRow)
            Ui.shell.appMenu(app, true)
        else
            Ui.shell.launch(app)
    }

    arrowHandler: function (dir) {
        if (movingId === "")
            return false
        var step = dir === "left" ? -1 : dir === "right" ? 1 : dir === "up" ? -columns : columns
        if ((dir === "up" || dir === "down") && columns <= 1)
            return true
        var id = movingId
        lastNavId = "home:" + id
        Catalog.moveOnHome(id, step)
        Qt.callLater(function () { base.focusNav("home:" + id) })
        return true
    }
    // Escape never leaves the home screen
    backHandler: function () {
        if (movingId !== "") {
            movingId = ""
        } else if (editing) {
            editing = false
        } else {
            trail = null
            focusDefault()
        }
        return true
    }
}
