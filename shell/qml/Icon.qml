import QtQuick

Image {
    property string name
    property color tint: Theme.text
    property real size: 20
    width: Theme.px(size)
    height: width
    sourceSize: Qt.size(width, height)
    source: name === "" ? "" : "image://polaris/icon/" + name + "/" + Theme.hex(tint)
}
