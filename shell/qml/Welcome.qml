// Shown once, at the very first start.
import QtQuick

NavScope {
    id: welcome
    anchors.fill: parent
    opaque: true
    ownsCredit: true
    defaultItem: start
    Component.onDestruction: Host.setWelcomed()

    Rectangle { anchors.fill: parent; color: Qt.rgba(0.02, 0.025, 0.045, 0.60) }
    MouseArea { anchors.fill: parent }

    Column {
        anchors { centerIn: parent; verticalCenterOffset: -Theme.px(14) }
        width: Math.min(Theme.px(760), parent.width - Theme.px(80))
        spacing: Theme.px(18)
        Logo { size: 96; anchors.horizontalCenter: parent.horizontalCenter }
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: qsTr("Welcome")
            display: true
            size: 38
            font.weight: Font.Bold
        }
        Label {
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            text: qsTr("Use the arrows to move, OK to choose and Back to return. First make sure the whole picture is visible on your TV.")
            size: 17
            color: Theme.dim
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.px(10)
            Pill { navId: "welcome:cs"; text: "Čeština"; selected: Cfg.ui.language === "cs"; onActivated: Cfg.set("ui.language", "cs") }
            Pill { navId: "welcome:en"; text: "English"; selected: Cfg.ui.language === "en"; onActivated: Cfg.set("ui.language", "en") }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.px(14)
            Pill { navId: "welcome:picture"; text: qsTr("Adjust the picture"); onActivated: Ui.shell.open("wizard") }
            Pill { id: start; navId: "welcome:start"; text: qsTr("Get started"); primary: true; onActivated: welcome.closeRequested() }
        }
    }
    Credit {
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(18) }
    }
}
