// Processor, memory, swap and disk space, refreshed while the page is open.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Performance and storage")
    property var now: ({})

    function size(bytes) {
        return bytes >= 1073741824 ? (bytes / 1073741824).toLocaleString(Qt.locale(Cfg.ui.language), "f", 1) + " GB"
                                   : Math.round(bytes / 1048576) + " MB"
    }
    function used(part, whole) { return qsTr("%1 of %2").arg(size(part)).arg(size(whole)) }

    Timer {
        running: true
        repeat: true
        triggeredOnStart: true
        interval: 1500
        onTriggered: page.now = Sys.resources()
    }

    UsageBar {
        label: qsTr("Processor load")
        value: page.now.cpu >= 0 ? Math.round(page.now.cpu * 100) + " %" : "…"
        share: page.now.cpu === undefined ? -1 : page.now.cpu
        note: page.now.processor ? qsTr("%1, threads: %2").arg(page.now.processor).arg(page.now.cores) : ""
    }
    UsageBar {
        visible: page.now.memoryTotal > 0
        label: qsTr("Memory (RAM)")
        value: visible ? page.used(page.now.memoryUsed, page.now.memoryTotal) : ""
        share: visible ? page.now.memoryUsed / page.now.memoryTotal : -1
    }
    UsageBar {
        visible: page.now.swapTotal > 0
        label: qsTr("Swap")
        value: visible ? page.used(page.now.swapUsed, page.now.swapTotal) : ""
        share: visible ? page.now.swapUsed / page.now.swapTotal : -1
    }
    UsageBar {
        visible: page.now.diskTotal > 0
        label: qsTr("Disk space")
        value: visible ? qsTr("%1 free of %2").arg(page.size(page.now.diskFree)).arg(page.size(page.now.diskTotal)) : ""
        share: visible ? 1 - page.now.diskFree / page.now.diskTotal : -1
        note: page.now.live ? qsTr("The live system keeps new files in memory. They are gone after a restart.") : ""
    }
}
