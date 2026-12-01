// Sign-in at Plex: a code that is confirmed on a phone.
import QtQuick

Dialog {
    id: dialog
    readonly property var plex: Media.plex
    title: qsTr("Sign in to Plex")
    cardWidth: 560
    defaultItem: cancel
    Component.onCompleted: Media.plexStart()
    Component.onDestruction: Media.plexCancel()
    onPlexChanged: {
        if (plex.linked && !plex.running) {
            Ui.shell.toast(qsTr("Plex has been linked."), false)
            Qt.callLater(function () { Ui.shell.close(dialog) })
        }
    }

    Label {
        visible: dialog.plex.code === "" && dialog.plex.error === ""
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: qsTr("Asking Plex for a code…")
        color: Theme.dim
    }
    Column {
        visible: dialog.plex.code !== "" && dialog.plex.running === true
        width: parent.width
        spacing: Theme.px(8)
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: qsTr("Open %1 on your phone and enter this code:").arg(dialog.plex.url)
            color: Theme.dim
        }
        Label {
            objectName: "plexCode"
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: dialog.plex.code
            display: true
            size: 52
            font.weight: Font.Bold
            font.letterSpacing: Theme.px(8)
        }
        Image {
            visible: source != ""
            anchors.horizontalCenter: parent.horizontalCenter
            width: Theme.px(150)
            height: width
            sourceSize: Qt.size(width, height)
            smooth: false
            source: dialog.plex.url ? Host.qrUrl(dialog.plex.url) : ""
        }
    }
    Notice { visible: dialog.plex.error !== ""; warning: true; text: dialog.plex.error }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(12)
        Pill {
            navId: "plex:retry"
            visible: dialog.plex.error !== ""
            text: qsTr("Try again")
            onActivated: Media.plexStart()
        }
        Pill { id: cancel; navId: "plex:cancel"; text: qsTr("Cancel"); onActivated: dialog.closeRequested() }
    }
}
