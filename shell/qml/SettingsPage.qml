// One page of the settings: a heading and a column of rows.
import QtQuick

Column {
    id: page
    property string heading
    property Item preferred: null        // row selected when the page is entered
    width: parent ? parent.width : 0
    spacing: Theme.px(6)

    Label {
        visible: page.heading !== ""
        width: parent.width
        text: page.heading
        display: true
        size: 19
        font.weight: Font.DemiBold
        height: Theme.px(38)
    }
}
