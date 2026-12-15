import QtQuick

// Presentation only. All phases are supplied by the existing authenticated host.
Item {
    id: root
    width: 218
    height: 52
    property string phase: "idle"
    property bool presented: false
    property int displayOrientation: Screen.orientation
    property string edge: cameraEdge(displayOrientation)
    function cameraEdge(orientation) {
        switch (orientation) {
        case Qt.PortraitOrientation: return "right"
        case Qt.InvertedPortraitOrientation: return "left"
        case Qt.InvertedLandscapeOrientation: return "bottom"
        default: return "top"
        }
    }
    property string shownPhase: "searching"
    readonly property bool matched: shownPhase === "matched"
    readonly property bool guidance: shownPhase === "position" || shownPhase === "dark"
    readonly property bool scanning: shownPhase === "searching" || shownPhase === "analyzing"
    readonly property color accent: matched ? "#8de8b0" : guidance ? "#ffd28c" : "#e2efff"
    readonly property string caption: {
        switch (shownPhase) {
        case "analyzing": return "Verifying identity"
        case "position": return "Position your face"
        case "dark": return "Need more light"
        case "matched": return "Face verified"
        case "failed": return "Use your password"
        default: return "Looking for you"
        }
    }
    opacity: 0
    property real reveal: 0
    function resetVisual() {
        fade.stop()
        expand.stop()
        opacity = 0
        reveal = 0
    }
    onPhaseChanged: if (phase !== "idle") shownPhase = phase
    onPresentedChanged: {
        if (presented && phase !== "idle") shownPhase = phase
        fade.to = presented ? 1 : 0
        fade.duration = presented ? 90 : 140
        fade.restart()
        expand.to = presented ? 1 : 0
        expand.restart()
    }
    NumberAnimation { id: fade; target: root; property: "opacity"; easing.type: Easing.OutQuad }
    NumberAnimation { id: expand; target: root; property: "reveal"; duration: 180; easing.type: Easing.OutCubic }

    Rectangle {
        id: pill
        objectName: "gazePill"
        width: 44 + (Math.min(root.width - 8, Math.max(164, label.implicitWidth + 64)) - 44) * root.reveal
        height: 44
        x: root.edge === "left" ? 4 : root.edge === "right" ? root.width - width - 4 : (root.width - width) / 2
        y: (root.height - height) / 2
        radius: 22
        color: "#f01b1e24"
        border.width: 1
        border.color: root.matched ? "#588de8b0" : "#38ffffff"
        antialiasing: true
        clip: true
        Item {
            id: graphic
            objectName: "gazeIcon"
            width: 32; height: 32
            x: root.edge === "right" ? pill.width - 38 : 6
            anchors.verticalCenter: parent.verticalCenter

            Rectangle {
                anchors.fill: parent
                radius: 16
                color: root.matched ? "#308de8b0" : "#14ffffff"
                Behavior on color { ColorAnimation { duration: 100 } }
            }
            Canvas {
                id: symbol
                anchors.centerIn: parent
                width: 24; height: 24
                onPaint: {
                    const c = getContext("2d"); c.reset()
                    c.strokeStyle = root.accent
                    c.lineWidth = 1.65; c.lineCap = "round"; c.lineJoin = "round"
                    c.beginPath()
                    if (root.matched) {
                        c.lineWidth = 2.4
                        c.moveTo(5,12); c.lineTo(10,17); c.lineTo(20,7)
                        c.stroke(); return
                    }
                    if (root.shownPhase === "failed") {
                        c.arc(9,10,4,0,Math.PI*2); c.moveTo(12,13)
                        c.lineTo(20,21); c.moveTo(16,17); c.lineTo(19,14)
                        c.stroke(); return
                    }
                    c.moveTo(3,8); c.lineTo(3,3); c.lineTo(8,3)
                    c.moveTo(16,3); c.lineTo(21,3); c.lineTo(21,8)
                    c.moveTo(3,16); c.lineTo(3,21); c.lineTo(8,21)
                    c.moveTo(16,21); c.lineTo(21,21); c.lineTo(21,16)
                    c.stroke()
                    c.beginPath()
                    c.ellipse(8,6,8,9)
                    c.moveTo(5.5,19); c.quadraticCurveTo(12,13,18.5,19)
                    c.stroke()
                }
                Connections {
                    target: root
                    function onShownPhaseChanged() { symbol.requestPaint() }
                    function onAccentChanged() { symbol.requestPaint() }
                }
            }
            Rectangle {
                id: beam
                width: 20; height: 1.5
                radius: 1
                anchors.horizontalCenter: parent.horizontalCenter
                y: 7
                color: "#9bcfff"
                visible: root.scanning
                opacity: 0.9
                SequentialAnimation on y {
                    running: root.presented && root.scanning && root.visible
                    loops: Animation.Infinite
                    NumberAnimation { from: 7; to: 25; duration: root.shownPhase === "analyzing" ? 360 : 670; easing.type: Easing.InOutSine }
                    NumberAnimation { from: 25; to: 7; duration: root.shownPhase === "analyzing" ? 360 : 670; easing.type: Easing.InOutSine }
                }
            }
        }
        Text {
            id: label
            objectName: "gazeLabel"
            x: root.edge === "right" ? 12 : 46
            width: Math.max(0, pill.width - 56)
            anchors.verticalCenter: parent.verticalCenter
            opacity: Math.min(1, Math.max(0, (root.reveal - 0.15) / 0.65))
            text: root.caption
            font.pixelSize: 13
            font.weight: Font.DemiBold
            color: root.matched ? root.accent : "#f2f4f8"
            elide: Text.ElideRight
            textFormat: Text.PlainText
        }
    }
}
