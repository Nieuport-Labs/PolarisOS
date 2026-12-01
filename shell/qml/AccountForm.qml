// A new account: name, colour, kind and optionally a PIN.
import QtQuick

Dialog {
    id: form
    property string name: ""
    property string pin: ""
    property string tone: "#2f6fed"
    property string kind: "user"         // user | child | admin
    property string problem: ""
    property bool busy: false
    title: qsTr("New account")
    cardWidth: 640
    defaultItem: nameRow

    function create() {
        if (busy)
            return
        if (name === "") {
            problem = qsTr("Enter a name.")
            return
        }
        var request = { op: "create", name: name, color: tone, admin: kind === "admin", child: kind === "child" }
        if (pin !== "")
            request.pin = pin
        var shell = Ui.shell
        var self = form        // the dialog may be closed before the answer arrives
        busy = true
        problem = ""
        shell.adminRequest(request, function (reply) {
            // the dialog may have been closed while an administrator confirmed
            if (shell.stack.indexOf(self) >= 0) {
                self.busy = false
                if (!reply.ok) {
                    self.problem = reply.text
                    return
                }
                shell.close(self)
            }
            shell.toast(reply.ok ? qsTr("The account %1 has been created.").arg(reply.account.name) : reply.text, !reply.ok)
        })
    }

    ActionRow {
        id: nameRow
        navId: "form:name"
        label: qsTr("Your name")
        value: form.name !== "" ? form.name : qsTr("enter")
        onActivated: Ui.shell.input(qsTr("Your name"), form.name, {}, function (v) { form.name = v.trim(); form.problem = "" })
    }
    SwatchRow {
        navId: "form:color"
        label: qsTr("Profile colour")
        colors: ["#2f6fed", "#b0457a", "#2c8a63", "#b46a1f", "#6d4bd1"]
        current: form.tone
        onChosen: function (c) { form.tone = c }
    }
    ChoiceRow {
        navId: "form:kind"
        label: qsTr("Account type")
        options: [{ value: "user", label: qsTr("User") }, { value: "child", label: qsTr("Child") },
                  { value: "admin", label: qsTr("Administrator") }]
        current: form.kind
        onChosen: function (v) { form.kind = v }
    }
    ActionRow {
        navId: "form:pin"
        label: "PIN"
        value: form.pin !== "" ? qsTr("Set") : qsTr("No PIN")
        description: form.kind === "admin" && form.pin === ""
                     ? qsTr("Without a PIN anyone at the television can manage accounts.") : ""
        onActivated: {
            if (form.pin !== "")
                form.pin = ""
            else
                Ui.shell.askNewPin({ name: form.name, avatar: { color: form.tone, image: "" } },
                                   function (p) { form.pin = p })
        }
    }
    Notice { visible: form.problem !== ""; warning: true; text: form.problem }
    Row {
        anchors.right: parent.right
        spacing: Theme.px(12)
        Pill { navId: "form:cancel"; text: qsTr("Cancel"); onActivated: form.closeRequested() }
        Pill { navId: "form:create"; primary: true; text: form.busy ? qsTr("Working…") : qsTr("Create account"); onActivated: form.create() }
    }
}
