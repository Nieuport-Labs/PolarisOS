// Text entry usable with arrows and OK; a physical or phone keyboard types directly.
import QtQuick

Dialog {
    id: keyboard
    property string initial: ""
    property string value: initial
    property bool password: false
    property bool revealed: false
    property var done: null
    property string keyLayer: "abc"         // abc | accents | symbols
    property bool shift: false
    property bool typing: false          // last input came from a real keyboard: Enter submits
    readonly property var rows: {
        if (keyLayer === "symbols")
            return ["1234567890", "!\"#$%&'()*", "+,-./:;<=>", "?@[\\]^_`{|"]
        if (keyLayer === "accents")
            return ["1234567890", "ěščřžýáíé", "úůďťňóľĺŕ", "äöüôß€§°~}"]
        var qwertz = Cfg.ui.language !== "en"
        return ["1234567890", qwertz ? "qwertzuiop" : "qwertyuiop", "asdfghjkl@",
                (qwertz ? "yxcvbnm" : "zxcvbnm") + ".-_"]
    }
    cardWidth: 760
    defaultItem: {
        var items = keyboard.items()
        return items.length > 10 ? items[10] : null
    }

    function insert(text) {
        if (value.length < 256)
            value += text
    }
    function erase() { value = value.slice(0, -1) }
    function submit() {
        var callback = done, result = value
        Ui.shell.close(keyboard)
        if (callback)
            callback(result)
    }

    keyHandler: function (event) {
        if (event.key === Qt.Key_Left || event.key === Qt.Key_Right || event.key === Qt.Key_Up || event.key === Qt.Key_Down) {
            typing = false
            return false
        }
        if (event.key === Qt.Key_Backspace) {
            typing = true
            erase()
            return true
        }
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (!typing)
                return false
            submit()
            return true
        }
        if (event.text.length > 0 && event.text.charCodeAt(0) >= 32 && event.text.charCodeAt(0) !== 127
                && !(event.modifiers & Qt.ControlModifier)) {
            typing = true
            insert(event.text)
            return true
        }
        return false
    }

    Rectangle {
        width: parent.width
        height: Theme.px(52)
        radius: Theme.px(12)
        color: Qt.rgba(0, 0, 0, 0.45)
        border.width: Theme.px(2)
        border.color: Theme.accent
        Text {
            anchors { fill: parent; leftMargin: Theme.px(16); rightMargin: Theme.px(16) }
            text: (keyboard.password && !keyboard.revealed ? "•".repeat(keyboard.value.length) : keyboard.value) + "▏"
            textFormat: Text.PlainText
            color: Theme.text
            font.family: Theme.bodyFont
            font.pixelSize: Theme.px(21)
            elide: Text.ElideLeft
            verticalAlignment: Text.AlignVCenter
        }
    }
    Item { width: 1; height: Theme.px(2) }
    Repeater {
        model: 4
        Row {
            id: keyRow
            required property int index
            readonly property string keys: keyboard.rows[index]
            anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
            spacing: Theme.px(9)
            Repeater {
                model: keyRow.keys.length
                Pill {
                    required property int index
                    readonly property string ch: keyboard.shift ? keyRow.keys.charAt(index).toUpperCase() : keyRow.keys.charAt(index)
                    navId: "key:" + keyRow.index + ":" + index
                    text: ch
                    width: Theme.px(62)
                    height: Theme.px(44)
                    pad: 2
                    textSize: 19
                    radius: Theme.px(10)
                    spaceActivates: false
                    enterActivates: !keyboard.typing
                    onActivated: keyboard.insert(ch)
                }
            }
        }
    }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: Theme.px(9)
        Pill {
            navId: "key:shift"; icon: "shift"; width: Theme.px(86); height: Theme.px(44); radius: Theme.px(10)
            selected: keyboard.shift; spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.shift = !keyboard.shift
        }
        Pill {
            navId: "key:accents"; text: keyboard.keyLayer === "accents" ? "abc" : "ěšč"; width: Theme.px(86); height: Theme.px(44)
            radius: Theme.px(10); spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.keyLayer = keyboard.keyLayer === "accents" ? "abc" : "accents"
        }
        Pill {
            navId: "key:symbols"; text: keyboard.keyLayer === "symbols" ? "abc" : "#+="; width: Theme.px(86); height: Theme.px(44)
            radius: Theme.px(10); spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.keyLayer = keyboard.keyLayer === "symbols" ? "abc" : "symbols"
        }
        Pill {
            navId: "key:space"; text: qsTr("Space"); width: Theme.px(220); height: Theme.px(44); radius: Theme.px(10)
            spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.insert(" ")
        }
        Pill {
            navId: "key:slash"; text: "/"; width: Theme.px(62); height: Theme.px(44); radius: Theme.px(10); pad: 2
            spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.insert("/")
        }
        Pill {
            navId: "key:erase"; icon: "backspace"; width: Theme.px(100); height: Theme.px(44); radius: Theme.px(10)
            spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.erase()
        }
    }
    Item { width: 1; height: Theme.px(2) }
    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: Theme.px(12)
        Pill { navId: "key:cancel"; text: qsTr("Cancel"); spaceActivates: false; enterActivates: !keyboard.typing; onActivated: keyboard.closeRequested() }
        Pill { navId: "key:clear"; text: qsTr("Clear"); spaceActivates: false; enterActivates: !keyboard.typing; onActivated: keyboard.value = "" }
        Pill {
            navId: "key:reveal"; visible: keyboard.password; selected: keyboard.revealed
            text: qsTr("Show password"); spaceActivates: false; enterActivates: !keyboard.typing
            onActivated: keyboard.revealed = !keyboard.revealed
        }
        Pill { navId: "key:done"; text: qsTr("Done"); primary: true; spaceActivates: false; enterActivates: !keyboard.typing; onActivated: keyboard.submit() }
    }
}
