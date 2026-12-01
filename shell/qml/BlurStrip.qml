// The left edge of a scrolled row, blurred and fading out to the right. Needs a GPU;
// it is a small strip (150 x one row), re-rendered only when the row moves.
import QtQuick
import QtQuick.Effects

Item {
    id: strip
    property Item source: null

    ShaderEffectSource {
        id: copy
        anchors.fill: parent
        visible: false
        sourceItem: strip.source
        sourceRect: Qt.rect(0, 0, strip.width, strip.height)
        live: true
    }
    Item {
        id: mask
        anchors.fill: parent
        visible: false
        layer.enabled: true
        Rectangle {
            anchors.fill: parent
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "#ff000000" }
                GradientStop { position: 0.35; color: "#ff000000" }
                GradientStop { position: 1.0; color: "#00000000" }
            }
        }
    }
    MultiEffect {
        anchors.fill: parent
        source: copy
        autoPaddingEnabled: false
        blurEnabled: true
        blurMax: 24
        blur: 1.0
        maskEnabled: true
        maskSource: mask
        // without these the mask is a hard threshold: this follows its alpha smoothly
        maskThresholdMin: 0.5
        maskSpreadAtMin: 1.0
    }
}
