// First start. Part one runs on the login screen (language, picture, network, first
// account), part two in the new account's session (applications, browser, controls, media).
import QtQuick

NavScope {
    id: wizard
    anchors.fill: parent
    opaque: true
    property bool greeter: false
    property int index: 0
    property bool creating: false
    property string problem: ""
    // the first account
    property string accountName: ""
    property string tone: "#2f6fed"
    property string pin: ""
    property bool autologin: false

    readonly property var steps: greeter ? ["language", "picture", "network", "account"]
        : (Accounts.installed ? [] : ["language", "picture"]).concat(["apps", "browser", "controls", "media", "done"])
    readonly property string step: steps[Math.min(index, steps.length - 1)]
    // one bar over both halves
    readonly property int offset: !greeter && Accounts.installed ? 4 : 0
    readonly property int total: greeter || Accounts.installed ? 8 : steps.length - 1
    defaultItem: {
        var body = loader.item ? firstOf(loader) : null
        return step === "done" || !body ? next : body
    }
    Component.onDestruction: if (!greeter) Host.setWelcomed()

    function firstOf(parent) {
        var all = items()
        for (var i = 0; i < all.length; ++i)
            for (var p = all[i].parent; p; p = p.parent)
                if (p === parent)
                    return all[i]
        return null
    }
    function go(to) {
        if (to < 0 || to >= steps.length)
            return
        problem = ""
        trail = null
        index = to
        flick.settle()
        flick.contentY = 0
        Qt.callLater(function () { if (wizard.activeFocus) wizard.focusDefault() })
    }
    function show(name) {
        var at = steps.indexOf(name)
        if (at >= 0)
            go(at)
    }
    function advance() {
        if (step === "account")
            createAccount()
        else if (index + 1 < steps.length)
            go(index + 1)
        else
            closeRequested()
    }
    function skip() {
        var shell = Ui.shell
        shell.confirm(qsTr("Skip the setup"), qsTr("Everything can be changed later in Settings."), qsTr("Skip"),
                      function () { shell.close(wizard) })
    }
    function createAccount() {
        if (creating)
            return
        if (accountName === "") {
            problem = qsTr("Enter a name.")
            return
        }
        creating = true
        problem = ""
        var request = { op: "create_first_admin", name: accountName, color: tone }
        if (pin !== "")
            request.pin = pin
        var shell = Ui.shell
        var secret = pin, auto = autologin
        Accounts.request(shell, request, function (reply) {
            if (!reply.ok) {
                if (shell.stack.indexOf(wizard) >= 0) {
                    wizard.creating = false
                    wizard.problem = reply.text
                } else {
                    shell.toast(reply.text, true)
                }
                return
            }
            var id = reply.account.id
            // a failed sign-in leads to the account list, where it can be tried again
            var signIn = function () {
                shell.login(id, secret, null, function () { shell.closeAll() })
            }
            if (auto) {
                var auth = { admin: id }
                if (secret !== "")
                    auth.pin = secret
                Accounts.request(shell, { op: "set_autologin", id: id, auth: auth }, function (r) {
                    if (!r.ok)
                        shell.toast(r.text, true)
                    signIn()
                })
            } else {
                signIn()
            }
        })
    }
    function title(name) {
        return name === "language" ? qsTr("Language") : name === "picture" ? qsTr("Picture")
             : name === "network" ? qsTr("Network") : name === "account" ? qsTr("Your account")
             : name === "apps" ? qsTr("Applications") : name === "browser" ? qsTr("Browser")
             : name === "controls" ? qsTr("Controls") : name === "media" ? qsTr("Your own films and series")
             : qsTr("All set")
    }
    function hint(name) {
        return name === "language" ? qsTr("Use the arrows to move, OK to choose and Back to return.")
             : name === "picture" ? qsTr("If your TV cuts off the edges, move them until you see the whole picture.")
             : name === "network" ? qsTr("Streaming services need a connection. A cable needs no setup.")
             : name === "account" ? qsTr("The first account is the administrator of the device.")
             : name === "apps" ? qsTr("What will be on the home screen.")
             : name === "browser" ? qsTr("How web services open.")
             : name === "controls" ? qsTr("You can change this in Settings at any time.")
             : name === "media" ? qsTr("Optional. A server fills the row Continue watching.")
             : qsTr("Everything can be changed later in Settings.")
    }

    backHandler: function () {
        if (index > 0)
            go(index - 1)
        else if (!greeter)
            skip()
        return true
    }

    GreeterBackground { anchors.fill: parent }
    MouseArea { anchors.fill: parent; onWheel: function (wheel) { wheel.accepted = true } }

    Column {
        id: head
        y: Theme.px(30)
        width: parent.width
        spacing: Theme.px(10)
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: Theme.px(8)
            Repeater {
                model: wizard.total
                Rectangle {
                    required property int index
                    width: Theme.px(46)
                    height: Theme.px(5)
                    radius: height / 2
                    color: index <= wizard.offset + wizard.index ? Theme.accent : Qt.rgba(1, 1, 1, 0.16)
                }
            }
        }
        Label {
            objectName: "setupTitle"
            width: parent.width - Theme.px(80)
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            text: wizard.title(wizard.step)
            display: true
            size: 30
            font.weight: Font.DemiBold
        }
        Label {
            width: Math.min(parent.width - Theme.px(80), Theme.px(720))
            anchors.horizontalCenter: parent.horizontalCenter
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            maximumLineCount: 2
            text: wizard.hint(wizard.step)
            size: 14
            color: Theme.dim
        }
    }

    TvFlick {
        id: flick
        anchors { top: head.bottom; topMargin: Theme.px(14); bottom: foot.top; bottomMargin: Theme.px(14); horizontalCenter: parent.horizontalCenter }
        width: Math.min(parent.width - Theme.px(40), Theme.px(704))
        contentWidth: width
        contentHeight: loader.height + Theme.px(16)
        revealAbove: Theme.px(46)
        Loader {
            id: loader
            x: Theme.px(16)
            y: Theme.px(8)
            width: flick.width - Theme.px(32)
            sourceComponent: ({ language: languageC, picture: pictureC, network: networkC, account: accountC,
                                apps: appsC, browser: browserC, controls: controlsC, media: mediaC })[wizard.step] || null
        }
    }

    Row {
        id: foot
        anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: Theme.px(26) }
        height: Theme.px(48)
        spacing: Theme.px(14)
        Pill {
            navId: "setup:back"
            visible: wizard.index > 0
            height: Theme.px(48); radius: Theme.px(16); pad: 30
            text: qsTr("Back")
            onActivated: wizard.go(wizard.index - 1)
        }
        Pill {
            navId: "setup:skip"
            visible: !wizard.greeter && wizard.step !== "done"
            height: Theme.px(48); radius: Theme.px(16); pad: 30
            text: qsTr("Skip the setup")
            onActivated: wizard.skip()
        }
        Pill {
            id: next
            navId: "setup:next"
            primary: true
            height: Theme.px(48); radius: Theme.px(16); pad: 30
            text: wizard.step === "account" ? (wizard.creating ? qsTr("Working…") : qsTr("Create account"))
                : wizard.step === "done" ? qsTr("Finish") : qsTr("Continue")
            onActivated: wizard.advance()
        }
    }

    Component {
        id: languageC
        Column {
            spacing: Theme.px(6)
            Repeater {
                // language names are shown in their own language
                model: [{ id: "cs", name: "Čeština" }, { id: "en", name: "English" }]
                ActionRow {
                    required property var modelData
                    navId: "setup:lang:" + modelData.id
                    icon: Cfg.ui.language === modelData.id ? "check" : "globe"
                    label: modelData.name
                    chevron: false
                    onActivated: {
                        Cfg.set("ui.language", modelData.id)
                        if (wizard.greeter)
                            Picture.setDeviceLanguage(modelData.id)
                    }
                }
            }
        }
    }
    Component { id: pictureC; PicturePage { heading: "" } }
    Component { id: networkC; WifiPage { heading: "" } }
    Component {
        id: accountC
        Column {
            spacing: Theme.px(6)
            ActionRow {
                navId: "setup:name"
                label: qsTr("Your name")
                value: wizard.accountName !== "" ? wizard.accountName : qsTr("enter")
                onActivated: Ui.shell.input(qsTr("Your name"), wizard.accountName, {}, function (v) {
                    wizard.accountName = v.trim()
                    wizard.problem = ""
                })
            }
            SwatchRow {
                navId: "setup:color"
                label: qsTr("Profile colour")
                colors: ["#2f6fed", "#b0457a", "#2c8a63", "#b46a1f", "#6d4bd1"]
                current: wizard.tone
                onChosen: function (c) { wizard.tone = c }
            }
            ActionRow {
                navId: "setup:pin"
                label: "PIN"
                value: wizard.pin !== "" ? qsTr("Set") : qsTr("No PIN")
                description: wizard.pin === "" ? qsTr("Recommended: without it anyone at the television can manage accounts.") : ""
                onActivated: {
                    if (wizard.pin !== "")
                        wizard.pin = ""
                    else
                        Ui.shell.askNewPin({ name: wizard.accountName, avatar: { color: wizard.tone, image: "" } },
                                           function (p) { wizard.pin = p })
                }
            }
            ActionRow {
                navId: "setup:autologin"
                label: qsTr("Sign in automatically after the start")
                description: wizard.pin !== "" ? qsTr("This skips the PIN of your account.") : ""
                toggle: true
                on: wizard.autologin
                onActivated: wizard.autologin = !wizard.autologin
            }
            Notice { visible: wizard.problem !== ""; warning: true; text: wizard.problem }
        }
    }
    Component {
        id: appsC
        Column {
            spacing: Theme.px(6)
            Repeater {
                model: Catalog.all.filter(function (a) { return a.installed })
                ActionRow {
                    required property var modelData
                    navId: "setup:app:" + modelData.id
                    label: modelData.name
                    toggle: true
                    on: {
                        var shown = Catalog.home    // follows the home screen
                        return Catalog.isOnHome(modelData.id)
                    }
                    onActivated: {
                        if (on)
                            Ui.shell.removeFromHome(modelData.id)
                        else
                            Catalog.addToHome(modelData.id)
                    }
                }
            }
        }
    }
    Component { id: browserC; BrowserPage { heading: ""; homeActions: false } }
    Component {
        id: controlsC
        Column {
            spacing: Theme.px(6)
            ActionRow {
                navId: "setup:phone"
                icon: "phone"
                label: qsTr("Phone as a remote")
                description: qsTr("Control PolarisOS and type text from a phone on the same network.")
                toggle: true
                on: Cfg.remote.phone
                onActivated: Cfg.set("remote.phone", !Cfg.remote.phone)
            }
            ActionRow {
                navId: "setup:bluetooth"
                icon: "bluetooth"
                label: qsTr("Pair Bluetooth devices")
                onActivated: Ui.shell.open("settings", { page: "bluetooth" })
            }
            ChoiceRow {
                navId: "hotcorner"
                label: qsTr("Hot corner for the mouse")
                options: [{ value: "top-left", label: qsTr("Top left") }, { value: "top-right", label: qsTr("Top right") },
                          { value: "off", label: qsTr("Off") }]
                current: Cfg.ui.hotCorner
                onChosen: function (v) { Cfg.set("ui.hotCorner", v) }
            }
            ActionRow {
                navId: "setup:cec"
                icon: "flask"
                label: qsTr("TV remote over HDMI-CEC (experimental)")
                description: qsTr("Control PolarisOS with the remote of your TV. Needs CEC hardware.")
                toggle: true
                on: Cfg.experimental.cec
                onActivated: Cfg.set("experimental.cec", !Cfg.experimental.cec)
            }
        }
    }
    Component { id: mediaC; MediaPage { heading: "" } }
}
