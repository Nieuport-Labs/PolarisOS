import QtQuick

Window {
    width: 1280
    height: 720
    title: "PolarisOS"
    color: Theme.night

    Loader {
        anchors.fill: parent
        focus: true
        sourceComponent: Host.greeter ? greeterC : shellC
    }
    Component { id: shellC; Shell {} }
    Component { id: greeterC; Greeter {} }
}
