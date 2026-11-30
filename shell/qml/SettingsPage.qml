// One page of the settings: a heading and a column of rows.
import QtQuick

Column {
    id: page
    property string heading
    property Item preferred: null        // row selected when the page is entered
    width: parent ? parent.width : 0
    spacing: Theme.px(8)

    Label {
        width: parent.width
        text: page.heading
        display: true
        size: 22
        font.weight: Font.DemiBold
        height: Theme.px(34)
    }
}
