// Handle on the running shell so that any screen can open dialogs, toasts and other screens.
pragma Singleton
import QtQuick

QtObject {
    property var shell: null
}
