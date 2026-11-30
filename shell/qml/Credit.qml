// The official credit line (branding/out/credit.svg) on a faint backing for contrast.
import QtQuick

Rectangle {
    id: root
    objectName: "credit"
    readonly property string text: "Built with <3 by Nieuport Labs"
    property bool strong: false
    property real size: 22
    width: image.width + Theme.px(6)
    height: image.height
    radius: height / 2
    color: Qt.rgba(0.02, 0.03, 0.05, strong ? 0.62 : 0.28)
    Accessible.role: Accessible.StaticText
    Accessible.name: text

    Image {
        id: image
        anchors.centerIn: parent
        height: Theme.px(root.size)
        width: Math.round(height * 520 / 44)
        sourceSize: Qt.size(width, height)
        source: "qrc:/branding/credit.svg"
    }
}
