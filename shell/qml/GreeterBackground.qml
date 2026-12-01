// The background of the login screen, the PIN pad and the setup wizard.
import QtQuick

Rectangle {
    gradient: Gradient {
        GradientStop { position: 0.0; color: "#1a1f2d" }
        GradientStop { position: 0.35; color: "#12151d" }
        GradientStop { position: 0.62; color: Theme.night }
    }
}
