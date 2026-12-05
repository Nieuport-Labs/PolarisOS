// Shared metrics and colours. All sizes are designed on a 1280x720 canvas and multiplied by u.
pragma Singleton
import QtQuick

QtObject {
    id: theme
    property real u: 1
    readonly property color accent: Cfg.ui.accent
    readonly property color onAccent: (0.299 * accent.r + 0.587 * accent.g + 0.114 * accent.b) > 0.5 ? "#06101f" : "#ffffff"
    // graphite background with light, rounded controls; focus turns a control light
    // The home and login screens lie on pictures that are dark, so they keep the dark colours;
    // the light mode applies to the screens that cover them (settings, apps, store...).
    property bool wall: true
    readonly property bool bright: Cfg.ui.theme === "light" && !wall
    readonly property real interfaceScale: Cfg.ui.scale === "small" ? 0.88 : Cfg.ui.scale === "large" ? 1.15
                                         : Cfg.ui.scale === "huge" ? 1.3 : 1
    // performance profile: full | balanced (shorter animations, no blur) | lite (no animations, no blur)
    readonly property bool effects: Cfg.ui.performance === "full"
    function motion(ms) {
        return Cfg.ui.performance === "lite" ? 0 : Cfg.ui.performance === "balanced" ? Math.round(ms * 0.6) : ms
    }
    readonly property color text: bright ? "#15171b" : "#f2f3f5"
    readonly property color soft: bright ? "#4a4e57" : "#bfc2c9"
    readonly property color dim: bright ? "#6b707a" : "#9a9ea7"
    readonly property color night: bright ? "#eceef2" : "#0b0c0e"
    readonly property color light: bright ? "#15171b" : "#f2f3f5"
    readonly property color ink: bright ? "#f2f3f5" : "#0b0c0e"
    readonly property color chip: bright ? Qt.rgba(0, 0, 0, 0.07) : Qt.rgba(1, 1, 1, 0.09)
    readonly property color card: bright ? "#ffffff" : "#17181b"
    readonly property color raised: bright ? "#e1e4ea" : "#222429"
    readonly property color panel: bright ? "#f7f8fa" : "#17181c"
    readonly property color popup: bright ? "#ffffff" : "#1a1c20"
    readonly property color line: bright ? "#d4d8df" : "#2c2f35"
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
