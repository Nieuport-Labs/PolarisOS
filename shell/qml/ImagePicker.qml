// Browse folders and pick a wallpaper picture with the remote.
import QtQuick

Dialog {
    id: picker
    property string dir: ""
    property var chosen: null            // function(path); without it the picture becomes the wallpaper
    readonly property var entries: Host.listPictures(dir)
    title: qsTr("Choose a picture")
    cardWidth: 640

    function enter(path) {
        dir = path
        lastNavId = ""
        Qt.callLater(function () { picker.focusDefault() })
    }

    Label {
        width: parent.width
        text: picker.dir !== "" ? picker.dir : qsTr("Places")
        size: 13
        color: Theme.dim
        elide: Text.ElideMiddle
    }
    ActionRow {
        navId: "pick:up"
        visible: picker.dir !== ""
        label: "‹ " + qsTr("Up")
        chevron: false
        onActivated: picker.enter(Host.parentDir(picker.dir))
    }
    Notice {
        visible: picker.entries.length === 0
        text: qsTr("No pictures here. Copy a PNG or JPEG file to the Pictures folder or plug in a USB drive.")
    }
    Repeater {
        model: picker.entries
        ActionRow {
            required property var modelData
            navId: "pick:" + modelData.path
            label: modelData.name
            value: modelData.dir ? qsTr("folder") : ""
            chevron: modelData.dir
            onActivated: {
                if (modelData.dir) {
                    picker.enter(modelData.path)
                } else if (Host.isReadableImage(modelData.path)) {
                    var path = modelData.path, then = picker.chosen
                    picker.closeRequested()
                    if (then)
                        then(path)
                    else
                        Cfg.set("ui.wallpaperImage", path)
                } else {
                    Ui.shell.toast(qsTr("This picture cannot be read."), true)
                }
            }
        }
    }
    Pill { navId: "pick:cancel"; text: qsTr("Cancel"); anchors.right: parent.right; onActivated: picker.closeRequested() }
}
