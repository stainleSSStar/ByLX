import QtQuick 2.15
import QtQuick.Controls 2.15
import Calamares.Companion 1.0

Rectangle {
    anchors.fill: parent
    color: "#0B1026"

    Image {
        id: backdrop
        anchors.fill: parent
        source: "welcome.png"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.72
    }

    Rectangle {
        anchors.fill: parent
        color: "#0B1026"
        opacity: 0.28
    }

    Column {
        anchors.centerIn: parent
        spacing: 18

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "ByLX"
            color: "#E6F6FF"
            font.pixelSize: 54
            font.bold: true
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Debian 13 · XFCE · XLibre"
            color: "#22D3EE"
            font.pixelSize: 22
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Broad hardware support. A calm, focused desktop."
            color: "#F472B6"
            font.pixelSize: 16
        }
    }
}
