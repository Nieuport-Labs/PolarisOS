// Installing PolarisOS from the live medium: pick a disk, confirm that it will be
// erased, watch the progress, restart.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Install PolarisOS")
    readonly property bool allowed: Accounts.me.admin === true
    readonly property bool busy: Installer.state === "starting" || Installer.state === "running"
    readonly property bool done: Installer.state === "done"
    Component.onCompleted: Installer.refresh()

    function size(bytes) {
        return bytes >= 1e12 ? (bytes / 1e12).toLocaleString(Qt.locale(Cfg.ui.language), "f", 1) + " TB"
                             : Math.round(bytes / 1e9) + " GB"
    }
    function title(disk) { return disk.model || disk.name }
    function about(disk) {
        var kind = disk.bus === "usb" ? qsTr("USB disk") : disk.bus === "nvme" ? "NVMe" : qsTr("Disk")
        var why = ({ medium: qsTr("PolarisOS is running from it"), mounted: qsTr("In use"),
                     busy: qsTr("In use"), small: qsTr("Too small, 16 GB is needed"),
                     readonly: qsTr("Cannot be written to") })[disk.reason]
        return kind + " · " + disk.name + (why ? " · " + why : "")
    }
    function stepText(step) {
        return ({ prepare: qsTr("Preparing"), partition: qsTr("Erasing the disk"),
                  format: qsTr("Formatting"), copy: qsTr("Copying the system"),
                  configure: qsTr("Setting up"), initramfs: qsTr("Preparing the start of the system"),
                  bootloader: qsTr("Installing the boot loader"), finish: qsTr("Finishing") })[step] || ""
    }
    function ask(disk) {
        Ui.shell.confirm(qsTr("Erase the whole disk?"),
            qsTr("Everything on %1 (%2) will be deleted for good, including any other operating system. This cannot be undone.")
                .arg(title(disk)).arg(size(disk.size)),
            qsTr("Erase and install"), function () { Installer.start(disk.id) })
    }

    Notice {
        visible: !page.allowed
        warning: true
        text: qsTr("Only an administrator can install the system.")
    }

    // ---- choosing -------------------------------------------------------------------
    Notice {
        visible: !page.busy && !page.done
        warning: true
        text: qsTr("The chosen disk is erased completely. Installing next to another system is not possible yet.")
    }
    Notice {
        visible: Installer.state === "failed"
        warning: true
        text: qsTr("The installation failed. %1").arg(Installer.message)
    }
    Notice {
        visible: !page.busy && !page.done && (Installer.problem !== "" || Installer.disks.length === 0)
        text: Installer.problem !== "" ? qsTr("The disks could not be read.") : qsTr("No disk was found.")
    }
    Repeater {
        model: page.busy || page.done ? [] : Installer.disks
        ActionRow {
            required property var modelData
            navId: "disk:" + modelData.name
            navEnabled: page.allowed && modelData.usable
            label: page.title(modelData)
            description: page.about(modelData)
            value: page.size(modelData.size)
            onActivated: page.ask(modelData)
        }
    }
    ActionRow {
        navId: "install:refresh"
        visible: !page.busy && !page.done
        label: qsTr("Look for disks again")
        onActivated: Installer.refresh()
    }

    // ---- progress -------------------------------------------------------------------
    UsageBar {
        visible: page.busy
        label: page.stepText(Installer.step)
        value: Installer.percent + " %"
        share: Installer.percent / 100
        note: qsTr("Do not switch the computer off and leave the USB stick plugged in.")
    }
    Notice {
        visible: page.done
        text: qsTr("PolarisOS is installed. Restart and remove the USB stick when the screen goes dark. The installed system asks for a new account.")
    }
    Row {
        visible: page.done
        leftPadding: Theme.px(4)
        Pill {
            navId: "install:reboot"
            icon: "restart"
            primary: true
            text: qsTr("Restart")
            onActivated: Ui.shell.powerAction("reboot")
        }
    }
}
