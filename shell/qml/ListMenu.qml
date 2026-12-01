// A list of actions: [{ text, icon, action }].
import QtQuick

Dialog {
    id: menu
    property var options: []
    cardWidth: 420

    Repeater {
        model: menu.options.length
        Pill {
            required property int index
            navId: "menu:" + index
            width: parent ? parent.width : 0
            alignLeft: true
            radius: Theme.px(16)
            flat: true
            text: menu.options[index].text
            icon: menu.options[index].icon || ""
            onActivated: {
                var action = menu.options[index].action
                Ui.shell.close(menu)
                action()
            }
        }
    }
}
