// Shared metrics and colours. All sizes are designed on a 1280x720 canvas and multiplied by u.
pragma Singleton
import QtQuick

QtObject {
    id: theme
    property real u: 1
    readonly property color accent: Cfg.ui.accent
    readonly property color onAccent: (0.299 * accent.r + 0.587 * accent.g + 0.114 * accent.b) > 0.5 ? "#06101f" : "#ffffff"
    readonly property color text: "#f3f5fa"
    readonly property color dim: "#a9b0c0"
    readonly property color night: "#0a0d16"
    readonly property color chip: Qt.rgba(1, 1, 1, 0.10)
    readonly property color card: Qt.rgba(1, 1, 1, 0.055)
    readonly property color panel: "#0e1118"
    readonly property color warn: "#ffb020"
    readonly property string displayFont: Host.displayFont
    readonly property string bodyFont: Host.bodyFont
    // strip at the bottom that no screen puts content into: the credit lives there
    readonly property real footer: 30 * u
    readonly property real tileScale: Cfg.ui.tileSize === "small" ? 0.84 : Cfg.ui.tileSize === "large" ? 1.2 : 1
    readonly property var locale: Qt.locale(Cfg.ui.language === "en" ? "en_GB" : "cs_CZ")

    property date now: new Date()
    readonly property Timer ticker: Timer {
        interval: 5000
        running: true
        repeat: true
        onTriggered: theme.now = new Date()
    }

    function px(n) { return Math.max(1, Math.round(n * u)) }
    function hex(c) { return String(c).slice(1) }
}
