// PIN entry with the arrows, the mouse or the number keys.
import QtQuick

NavScope {
    id: screen              // not "pad": that is a property of the buttons
    anchors.fill: parent
    opaque: true
    property var account: ({})
    property string heading
    property string hint
    property int digits: 0               // 0: any length from 4 to 8, confirmed with OK
    property string value: ""
    property string message: ""
    property int lockedFor: 0            // seconds of the pause after wrong attempts
    property bool busy: false
    property var submit: null            // function(pin)
    readonly property bool locked: lockedFor > 0
    defaultItem: {
        if (locked)
            return backKey
        var count = keys.count
        return count ? keys.itemAt(0) : null
    }

    function clear() { value = "" }
    function fail(text) {
        message = text
        value = ""
    }
    function lock(seconds) {
        lockedFor = Math.max(1, seconds)
        value = ""
        message = ""
        Qt.callLater(function () { screen.focusItem(backKey) })
    }
    function press(digit) {
        if (locked || busy || value.length >= (digits > 0 ? digits : 8))
            return
        message = ""
        value += digit
        if (digits > 0 && value.length === digits)
            done()
    }
    function erase() {
        if (!busy)
            value = value.slice(0, -1)
    }
    function done() {
        if (submit && !busy && !locked && value.length >= 4)
            submit(value)
    }
    onLockedChanged: if (!locked) Qt.callLater(function () { screen.focusDefault() })

    // Czech and Slovak keyboards give letters on the number row unless Shift is held.
    readonly property var numberRow: ({ "+": "1", "ě": "2", "ľ": "2", "š": "3", "č": "4", "ř": "5", "ť": "5",
                                        "ž": "6", "ý": "7", "á": "8", "í": "9", "é": "0" })
    keyHandler: function (event) {
        var digit = event.text >= "0" && event.text <= "9" ? event.text : numberRow[event.text]
        if (event.text.length === 1 && digit !== undefined) {
            if (!event.isAutoRepeat)
                press(digit)
            return true
        }
        if (event.key === Qt.Key_Backspace) {
            erase()
            return true
        }
        return false
    }

    Timer {
        interval: 1000
        repeat: true
        running: screen.locked
        onTriggered: screen.lockedFor -= 1
    }

    GreeterBackground { anchors.fill: parent }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    TvFlick {
        id: flick
        anchors { fill: parent; topMargin: Theme.px(10); bottomMargin: Theme.px(10) }
        contentWidth: width
        contentHeight: Math.max(height, column.height + Theme.px(20))
        Column {
            id: column
            width: flick.width
            y: Math.max(Theme.px(10), (flick.height - height) / 2)
            spacing: Theme.px(13)
            Avatar {
                visible: screen.account !== null && screen.account.name !== undefined
                account: screen.account
                size: 76
                anchors.horizontalCenter: parent.horizontalCenter
            }
            Label {
                width: parent.width - Theme.px(80)
                anchors.horizontalCenter: parent.horizontalCenter
                horizontalAlignment: Text.AlignHCenter
                text: screen.heading
                display: true
                size: 30
                font.weight: Font.DemiBold
            }
            Row {
                objectName: "pinDots"
                anchors.horizontalCenter: parent.horizontalCenter
                height: Theme.px(16)
                spacing: Theme.px(16)
                Repeater {
                    model: screen.digits > 0 ? screen.digits : Math.max(4, screen.value.length)
                    Rectangle {
                        required property int index
                        width: Theme.px(14)
                        height: width
                        radius: width / 2
                        anchors.verticalCenter: parent.verticalCenter
                        color: index < screen.value.length ? Theme.light : Qt.rgba(1, 1, 1, 0.18)
                    }
                }
            }
            Label {
                objectName: "pinMessage"
                width: Math.min(parent.width - Theme.px(60), Theme.px(520))
                height: Theme.px(36)
                anchors.horizontalCenter: parent.horizontalCenter
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                size: 14
                color: screen.locked || screen.message !== "" ? Theme.warn : Theme.dim
                text: screen.locked ? qsTr("Too many wrong attempts. Try again in %1.").arg(Accounts.waitText(screen.lockedFor))
                    : screen.busy ? qsTr("Checking…") : screen.message !== "" ? screen.message : screen.hint
            }
            Grid {
                anchors.horizontalCenter: parent.horizontalCenter
                columns: 3
                spacing: Theme.px(12)
                Repeater {
                    id: keys
                    model: ["1", "2", "3", "4", "5", "6", "7", "8", "9"]
                    PinKey {
                        required property string modelData
                        navId: "pin:" + modelData
                        text: modelData
                        navEnabled: !screen.locked
                        onActivated: screen.press(modelData)
                    }
                }
                PinKey { id: backKey; navId: "pin:back"; text: qsTr("Back"); textSize: 13; onActivated: screen.closeRequested() }
                PinKey { navId: "pin:0"; text: "0"; navEnabled: !screen.locked; onActivated: screen.press("0") }
                PinKey { navId: "pin:erase"; icon: "backspace"; Accessible.name: qsTr("Erase"); navEnabled: !screen.locked; onActivated: screen.erase() }
            }
            Pill {
                navId: "pin:ok"
                visible: screen.digits === 0
                navEnabled: screen.value.length >= 4 && !screen.locked
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.px(240)
                primary: true
                text: qsTr("Done")
                onActivated: screen.done()
            }
        }
    }
}
