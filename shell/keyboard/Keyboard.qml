// The on-screen keyboard shown over applications, for mouse and touch. Designed on
// 1040x344 units and scaled to the size of the window.
import QtQuick

Item {
    id: keyboard
    objectName: "keyboard"
    property string language: Cfg.ui.language === "en" ? "en" : "cs"
    property string keyLayer: "abc"      // abc | accents | symbols
    property bool shift: false
    signal closeRequested()

    readonly property real u: Math.max(0.1, Math.min(width / 1040, height / 344))
    readonly property color accent: Cfg.ui.accent
    readonly property var rows: {
        if (keyLayer === "symbols")
            return ["1234567890", "!\"#$%&'()*", "+,-./:;<=>", "?@[\\]^_`{|}~"]
        if (keyLayer === "accents")
            return language === "cs"
                    ? ["1234567890", "ěščřžýáíéů", "úďťňóľĺŕôä", "öüß€§°„“–…"]
                    : ["1234567890", "àáâäãåçèéê", "ëìíîïñòóôö", "øùúûüýÿß€£"]
        return language === "cs" ? ["1234567890", "qwertzuiop", "asdfghjkl-", "yxcvbnm,.@"]
                                 : ["1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm,.@"]
    }

    function shifted(c) {
        var upper = c.toUpperCase()
        return shift && upper.length === 1 ? upper : c
    }
    function toggleLayer(name) { keyLayer = keyLayer === name ? "abc" : name }

    component Key: Rectangle {
        id: key
        property string text
        property string icon
        property bool checked: false
        property bool repeats: false         // keeps typing while held
        property real units: 82              // width on the design canvas
        signal tapped()
        readonly property bool down: area.pressed && area.containsMouse
        readonly property color ink: down ? "#0b0c0e" : checked ? "#ffffff" : "#f2f3f5"

        width: Math.floor(units * keyboard.u)
        height: Math.floor(52 * keyboard.u)
        radius: 18 * keyboard.u
        antialiasing: true
        color: down ? "#f2f3f5" : checked ? keyboard.accent : area.containsMouse ? "#31343c" : "#23252b"

        Text {
            visible: key.icon === ""
            anchors.centerIn: parent
            text: key.text
            textFormat: Text.PlainText
            color: key.ink
            font.pixelSize: Math.max(1, Math.round((key.text.length > 1 ? 16 : 22) * keyboard.u))
            font.weight: Font.DemiBold
        }
        Image {
            visible: key.icon !== ""
            anchors.centerIn: parent
            width: Math.max(1, Math.round(24 * keyboard.u))
            height: width
            sourceSize: Qt.size(width, height)
            source: key.icon === "" ? "" : "image://polaris/icon/" + key.icon + "/" + String(key.ink).slice(1)
        }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onPressed: if (key.repeats) { key.tapped(); delay.restart() }
            onClicked: if (!key.repeats) key.tapped()
            // a fast second tap arrives as a double click only
            onDoubleClicked: if (key.repeats) { key.tapped(); delay.restart() } else key.tapped()
            onReleased: { delay.stop(); repeat.stop() }
            onCanceled: { delay.stop(); repeat.stop() }
            onExited: { delay.stop(); repeat.stop() }
        }
        Timer { id: delay; interval: 450; onTriggered: repeat.start() }
        Timer { id: repeat; interval: 70; repeat: true; onTriggered: key.tapped() }
    }

    component CharRow: Row {
        id: charRow
        property int row: 0
        readonly property string keys: keyboard.rows[row]
        property real available: 880         // design units for the characters
        spacing: Math.floor(8 * keyboard.u)
        Repeater {
            model: charRow.keys.length
            Key {
                required property int index
                readonly property string base: charRow.keys.charAt(index)
                objectName: "char:" + base
                text: keyboard.shifted(base)
                units: Math.min(82, (charRow.available - (charRow.keys.length - 1) * 8) / charRow.keys.length)
                onTapped: Typer.text(text)
            }
        }
    }

    Rectangle {
        id: panel
        anchors.fill: parent
        radius: 30 * keyboard.u
        color: "#1a1c20"
        border.width: 1
        border.color: "#2c2f35"
        antialiasing: true
    }
    // clicks between the keys stay here
    MouseArea { anchors.fill: parent }

    Column {
        anchors.centerIn: parent
        spacing: Math.floor(8 * keyboard.u)

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Math.floor(8 * keyboard.u)
            CharRow { row: 0 }
            Key {
                objectName: "key:BackSpace"; icon: "backspace"; units: 120; repeats: true
                onTapped: Typer.key("BackSpace", keyboard.shift)
            }
        }
        CharRow { row: 1; available: 1000; anchors.horizontalCenter: parent.horizontalCenter }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Math.floor(8 * keyboard.u)
            CharRow { row: 2 }
            Key {
                objectName: "key:Return"; icon: "enter"; units: 120
                onTapped: Typer.key("Return", keyboard.shift)
            }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Math.floor(8 * keyboard.u)
            Key {
                objectName: "key:shift"; icon: "shift"; units: 120; checked: keyboard.shift
                onTapped: keyboard.shift = !keyboard.shift
            }
            CharRow { row: 3 }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Math.floor(8 * keyboard.u)
            Key {
                objectName: "key:accents"; units: 80; checked: keyboard.keyLayer === "accents"
                text: keyboard.keyLayer === "accents" ? "abc" : keyboard.language === "cs" ? "ěšč" : "àéü"
                onTapped: keyboard.toggleLayer("accents")
            }
            Key {
                objectName: "key:symbols"; units: 80; checked: keyboard.keyLayer === "symbols"
                text: keyboard.keyLayer === "symbols" ? "abc" : "#+="
                onTapped: keyboard.toggleLayer("symbols")
            }
            Key {
                objectName: "key:language"; units: 66
                text: keyboard.language === "cs" ? "CZ" : "EN"
                onTapped: keyboard.language = keyboard.language === "cs" ? "en" : "cs"
            }
            Key {
                objectName: "key:space"; units: 292; text: qsTr("Space")
                onTapped: Typer.text(" ")
            }
            Repeater {
                model: ["Left", "Up", "Down", "Right"]
                Key {
                    required property string modelData
                    objectName: "key:" + modelData
                    icon: modelData.toLowerCase()
                    units: 66
                    repeats: true
                    onTapped: Typer.key(modelData, keyboard.shift)
                }
            }
            Key {
                objectName: "key:close"; icon: "close"; units: 120
                Accessible.name: qsTr("Close keyboard")
                onTapped: keyboard.closeRequested()
            }
        }
    }

    Text {
        visible: Typer.error !== ""
        anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: Math.round(2 * keyboard.u) }
        text: Typer.error
        color: "#ffb020"
        font.pixelSize: Math.max(1, Math.round(13 * keyboard.u))
    }
}
