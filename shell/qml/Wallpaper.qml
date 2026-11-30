// The chosen wallpaper: a custom picture if set and readable, otherwise the official one.
import QtQuick

Item {
    id: root
    readonly property string custom: Cfg.ui.wallpaperImage
    readonly property bool customShown: custom !== "" && photo.status === Image.Ready

    Image {
        anchors.fill: parent
        visible: !root.customShown
        // rendered once per window size, capped at 1080p to stay light on the GPU
        sourceSize: Qt.size(Math.min(1920, Math.max(1, root.width)), Math.min(1080, Math.max(1, root.height)))
        source: root.customShown ? "" : "image://polaris/wall/" + Cfg.ui.wallpaper
        fillMode: Image.PreserveAspectCrop
    }
    Image {
        id: photo
        anchors.fill: parent
        visible: root.customShown
        source: root.custom !== "" ? Host.fileUrl(root.custom) : ""
        sourceSize: Qt.size(1920, 1080)
        fillMode: Image.PreserveAspectCrop
        asynchronous: true
        clip: true
    }
    Rectangle { anchors.fill: parent; visible: root.customShown; color: Qt.rgba(0, 0, 0, 0.35) }
}
