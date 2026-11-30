// Yes/no question. The safe answer is preselected.
import QtQuick

Dialog {
    id: dialog
    property string message
    property string okText
    property var accept: null
    cardWidth: 460
    defaultItem: cancel

    Label {
        width: parent.width
        text: dialog.message
        wrapMode: Text.WordWrap
        color: Theme.dim
        bottomPadding: Theme.px(8)
    }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(12)
        Pill { id: cancel; navId: "confirm:cancel"; text: qsTr("Cancel"); onActivated: dialog.closeRequested() }
        Pill {
            navId: "confirm:ok"
            text: dialog.okText
            primary: true
            onActivated: {
                var action = dialog.accept
                Ui.shell.close(dialog)
                if (action)
                    action()
            }
        }
    }
}
