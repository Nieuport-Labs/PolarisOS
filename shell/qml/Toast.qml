// Short message above the footer. Never takes the focus.
import QtQuick

Item {
    id: toast
    objectName: "toast"
    property string message: ""
    property bool error: false

    function show(text, isError) {
        message = text
        error = isError
        timer.interval = isError ? 6000 : Math.max(2500, text.length * 80)
        timer.restart()
    }
    function hide() {
        timer.stop()
        message = ""
    }

    Timer { id: timer; onTriggered: toast.message = "" }

    Rectangle {
        visible: toast.message !== ""
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.footer + Theme.px(10) }
        width: Math.min(measure.implicitWidth + Theme.px(48), parent.width - Theme.px(80))
        height: label.height + Theme.px(24)
        radius: Theme.px(24)
        color: toast.error ? "#ffe1e4" : Theme.light
        Label { id: measure; visible: false; text: toast.message; size: 15; font.weight: Font.Bold }
        Label {
            id: label
            anchors.centerIn: parent
            width: parent.width - Theme.px(40)
            text: toast.message
            color: toast.error ? "#70101c" : Theme.night
            size: 15
            font.weight: Font.Bold
            wrapMode: Text.WordWrap
            maximumLineCount: 3
            horizontalAlignment: Text.AlignHCenter
        }
    }
}
