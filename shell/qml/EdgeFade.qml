// Rows fade out (and blur, with a GPU) at the left edge once they are scrolled.
import QtQuick

Item {
    id: fade
    objectName: "edgeFade"
    property Item source: null
    property bool shown: false
    // the software renderer has no shaders: there the gradient alone does the work
    readonly property bool gpu: GraphicsInfo.api !== GraphicsInfo.Software && GraphicsInfo.api !== GraphicsInfo.Unknown
    opacity: shown ? 1 : 0
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: Theme.motion(200) } }

    Loader {
        anchors.fill: parent
        active: fade.gpu && Theme.effects && fade.visible
        source: active ? "BlurStrip.qml" : ""
        onLoaded: item.source = Qt.binding(function () { return fade.source })
    }
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0.04; color: Qt.rgba(0.043, 0.047, 0.055, 1) }
            GradientStop { position: 0.24; color: Qt.rgba(0.043, 0.047, 0.055, 0.86) }
            GradientStop { position: 0.55; color: Qt.rgba(0.043, 0.047, 0.055, 0.42) }
            GradientStop { position: 1.0; color: Qt.rgba(0.043, 0.047, 0.055, 0) }
        }
    }
}
