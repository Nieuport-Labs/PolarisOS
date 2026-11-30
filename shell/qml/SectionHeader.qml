// Row title on the home screen; explains what to do while the home screen is edited.
import QtQuick

Item {
    id: header
    property string title
    property bool editable: false
    property var home: null
    height: Theme.px(34)

    Label {
        text: header.editable && header.home && header.home.editing
              ? (header.home.movingId !== "" ? qsTr("Move with the arrows, confirm with OK")
                                             : qsTr("Choose the application to change"))
              : header.title
        color: header.editable && header.home && header.home.editing ? Theme.accent : Theme.text
        display: true
        size: 17
        font.weight: Font.DemiBold
        height: parent.height
        width: parent.width
    }
}
