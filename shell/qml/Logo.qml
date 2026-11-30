// Official PolarisOS logo for dark backgrounds, sized by height; keeps its own proportions.
import QtQuick

Image {
    property real size: 40
    height: Theme.px(size)
    width: implicitHeight > 0 ? Math.round(height * implicitWidth / implicitHeight) : height * 5
    sourceSize.height: height
    fillMode: Image.PreserveAspectFit
    source: "qrc:/branding/logo-dark.svg"
    Accessible.name: "PolarisOS"
}
