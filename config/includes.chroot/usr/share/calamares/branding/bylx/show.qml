import QtQuick 2.15
import QtQuick.Controls 2.15

Rectangle {
    anchors.fill: parent
    color: "#0B1026"

    Image {
        id: backdrop
        anchors.fill: parent
        source: "/usr/share/backgrounds/bylx/byLX-wallpaper.jpg"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.78
    }

    Rectangle {
        anchors.fill: parent
        color: "#0B1026"
        opacity: 0.32
    }

    Column {
        anchors.centerIn: parent
        spacing: 18

        Image {
            anchors.horizontalCenter: parent.horizontalCenter
            source: "bylx-logo.png"
            fillMode: Image.PreserveAspectFit
            width: 168
            height: 168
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

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "fastfetch · mc · btop · Brave Origin"
            color: "#4ADE80"
            font.pixelSize: 14
        }
    }
}
