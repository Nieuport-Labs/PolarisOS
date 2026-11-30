import QtQuick

Text {
    property real size: 16
    property bool display: false
    color: Theme.text
    font.family: display ? Theme.displayFont : Theme.bodyFont
    font.pixelSize: Theme.px(size)
    textFormat: Text.PlainText
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
}
