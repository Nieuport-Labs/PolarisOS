// An account's picture, or its initial on the account colour.
import QtQuick

Item {
    id: avatar
    property var account: ({})
    property real size: 42
    readonly property string picture: account && account.avatar ? account.avatar.image || "" : ""
    readonly property string name: account && account.name ? account.name : ""
    width: Theme.px(size)
    height: width

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: avatar.account && avatar.account.avatar ? avatar.account.avatar.color : "#3b3f48"
        antialiasing: true
        Text {
            visible: photo.status !== Image.Ready
            anchors.centerIn: parent
            text: avatar.name.charAt(0).toUpperCase()
            textFormat: Text.PlainText
            color: "#ffffff"
            font.family: Theme.displayFont
            font.weight: Font.DemiBold
            font.pixelSize: Math.max(1, Math.round(avatar.width * 0.42))
        }
    }
    Image {
        id: photo
        anchors.fill: parent
        asynchronous: true
        sourceSize: Qt.size(Math.round(width), Math.round(height))
        source: avatar.picture !== "" && avatar.width > 1
                ? Host.pictureUrl(avatar.picture, Math.round(avatar.width / 2), -1, "#000000") : ""
    }
}
