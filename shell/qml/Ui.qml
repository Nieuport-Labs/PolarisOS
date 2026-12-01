// Handle on the running shell so that any screen can open dialogs, toasts and other screens.
pragma Singleton
import QtQuick

QtObject {
    property var shell: null
    property bool dragging: false    // a row is being dragged: hovering must not select
}
