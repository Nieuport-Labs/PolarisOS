// Shared metrics and colours. All sizes are designed on a 1280x720 canvas and multiplied by u.
pragma Singleton
import QtQuick

QtObject {
    id: theme
    property real u: 1
    readonly property color accent: Cfg.ui.accent
    readonly property color onAccent: (0.299 * accent.r + 0.587 * accent.g + 0.114 * accent.b) > 0.5 ? "#06101f" : "#ffffff"
    // graphite background with light, rounded controls; focus turns a control light
    readonly property color text: "#f2f3f5"
    readonly property color soft: "#bfc2c9"
    readonly property color dim: "#9a9ea7"
    readonly property color night: "#0b0c0e"
    readonly property color light: "#f2f3f5"
    readonly property color ink: "#0b0c0e"
    readonly property color chip: Qt.rgba(1, 1, 1, 0.09)
    readonly property color card: "#17181b"
    readonly property color raised: "#222429"
    readonly property color panel: "#17181c"
    readonly property color popup: "#1a1c20"
    readonly property color line: "#2c2f35"
    readonly property color warn: "#ffb020"
    readonly property string displayFont: Host.displayFont
    readonly property string bodyFont: Host.bodyFont
    // free space kept at the bottom of full screen pages
    readonly property real footer: 14 * u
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
