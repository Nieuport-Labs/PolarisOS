// Shown from the moment an application is started until its window appears.
import QtQuick

Item {
    id: starting
    objectName: "starting"
    property string appId: ""
    property string message: ""
    property int seconds: 0

    function show(id, text, limitSeconds) {
        appId = id
        message = text
        seconds = 0
        limit.interval = limitSeconds * 1000
        limit.restart()
    }
    function hide() {
        limit.stop()
        appId = ""
    }

    Timer { id: limit; onTriggered: starting.appId = "" }
    Timer { running: starting.appId !== ""; interval: 1000; repeat: true; onTriggered: starting.seconds++ }

    Rectangle {
        visible: starting.appId !== ""
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.footer + Theme.px(10) }
        width: Math.min(Theme.px(560), parent.width - Theme.px(80))
        height: column.height + Theme.px(28)
        radius: Theme.px(24)
        color: Theme.raised
        border.width: 1
        border.color: Qt.rgba(1, 1, 1, 0.2)
        Column {
            id: column
            anchors.centerIn: parent
            width: parent.width - Theme.px(48)
            spacing: Theme.px(10)
            Label {
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                size: 15
                font.weight: Font.Bold
                text: starting.message + (starting.seconds >= 3 ? "  " + starting.seconds + " s" : "")
            }
            Busy { width: parent.width }
        }
    }
}
