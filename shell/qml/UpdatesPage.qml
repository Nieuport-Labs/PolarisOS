// The updates application: the system (installed systems only) and the applications.
import QtQuick

SettingsPage {
    id: page
    heading: qsTr("Updates")
    readonly property bool allowed: Accounts.me.admin === true
    readonly property bool busy: Updates.state === "starting" || Updates.state === "running"
    readonly property bool done: Updates.state === "done"
    readonly property bool newer: Updates.offer.newer === true
    Component.onCompleted: {
        Updates.refresh()
        if (Updates.installed && !busy && !done)
            Updates.check()
    }

    Notice {
        visible: !Updates.installed
        text: qsTr("The live system cannot be updated. Install PolarisOS to a disk, or use a newer image.")
    }
    Notice { visible: Updates.installed; text: qsTr("Installed version") + ": " + Updates.version }
    Notice {
        visible: Updates.installed && !page.allowed
        warning: true
        text: qsTr("Only an administrator can update the system.")
    }
    Notice {
        visible: Updates.state === "failed"
        warning: true
        text: qsTr("The update failed. %1").arg(Updates.message)
    }
    Notice {
        visible: Updates.installed && !page.busy && !page.done && Updates.checkError !== ""
        warning: true
        text: qsTr("The update server cannot be reached.")
    }
    Notice {
        visible: Updates.installed && !page.busy && !page.done && Updates.offer.newer !== undefined
        text: page.newer ? qsTr("Version %1 is available (packages of %2).")
                               .arg(Updates.offer.version).arg(Updates.offer.snapshot)
                         : qsTr("PolarisOS is up to date.")
    }
    ActionRow {
        navId: "update:check"
        visible: Updates.installed && !page.busy && !page.done
        label: qsTr("Check for updates")
        value: Updates.checking ? qsTr("Checking…") : ""
        onActivated: Updates.check()
    }
    ActionRow {
        navId: "update:install"
        visible: Updates.installed && page.newer && !page.busy && !page.done
        navEnabled: page.allowed
        label: qsTr("Install the update")
        onActivated: Ui.shell.confirm(qsTr("Update PolarisOS?"),
            qsTr("The system is updated and has to restart afterwards. Your files, accounts and settings stay."),
            qsTr("Update"), function () { Updates.start() })
    }
    UsageBar {
        visible: page.busy
        label: ({ check: qsTr("Looking for the release"), download: qsTr("Downloading"),
                  install: qsTr("Installing") })[Updates.step] || qsTr("Updating…")
        value: Updates.percent + " %"
        share: Updates.percent / 100
        note: qsTr("Do not switch the computer off.")
    }
    Notice { visible: page.done; text: qsTr("The update is installed. Restart to finish.") }
    Row {
        visible: page.done
        leftPadding: Theme.px(4)
        Pill {
            navId: "update:reboot"
            icon: "restart"
            primary: true
            text: qsTr("Restart")
            onActivated: Ui.shell.powerAction("reboot")
        }
    }

    ActionRow {
        navId: "update:apps"
        label: qsTr("Update applications")
        description: qsTr("Applications from the Store and the downloaded browser")
        value: Updates.apps === "running" ? qsTr("Updating…") : ""
        onActivated: Updates.updateApps()
    }
    Notice { visible: Updates.apps === "done"; text: qsTr("Applications are up to date.") }
    Notice {
        visible: Updates.apps === "failed"
        warning: true
        text: qsTr("The applications could not be updated. %1").arg(Updates.appsMessage)
    }
}
