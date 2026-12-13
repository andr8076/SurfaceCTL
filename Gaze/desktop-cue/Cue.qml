import QtQuick

// Shared source: embedded into the native desktop cue and loaded by KDE's
// greeter. No input handlers, credentials, or authentication decisions.
Item {
    id: root
    width: 218
    height: 52
    property string phase: "idle"
    property bool presented: false
    // Both hosts use the actual display orientation, not a sensor reading.
    property int displayOrientation: Screen.orientation
    property string edge: cameraEdge(displayOrientation)
    function cameraEdge(orientation) {
        switch (orientation) {
        case Qt.PortraitOrientation: return "right";
        case Qt.InvertedPortraitOrientation: return "left";
        case Qt.InvertedLandscapeOrientation: return "bottom";
        default: return "top";
        }
    }
    property real reveal: 0
    property string shownPhase: "searching"
    readonly property bool scanning: shownPhase === "searching" || shownPhase === "analyzing" || shownPhase === "position" || shownPhase === "dark"
    readonly property bool matched: shownPhase === "matched"
    readonly property color accent: matched ? "#70e0a3" : (shownPhase === "dark" || shownPhase === "position" || shownPhase === "failed" ? "#ffcd76" : "#7bd9ff")
    readonly property string caption: {
        switch (shownPhase) {
        case "analyzing": return "Analyzing face…"
        case "position": return "Position your face"
        case "dark": return "Need more light"
        case "matched": return "Face verified"
        case "failed": return "Use your password"
        default: return "Look here"
        }
    }
    readonly property real diameter: 44
    readonly property real expandedWidth: Math.min(width - 8, Math.max(diameter, diameter + label.implicitWidth + 18))
    opacity: 0
    function resetVisual() {
        opening.stop();
        closing.stop();
        reveal = 0;
        opacity = 0;
    }
    onPhaseChanged: if (phase !== "idle") shownPhase = phase
    onPresentedChanged: {
        if (presented) {
            closing.stop();
            opening.stop();
            if (phase !== "idle") shownPhase = phase;
            opening.start();
        } else {
            opening.stop();
            closing.restart();
        }
    }
    SequentialAnimation {
        id: opening
        NumberAnimation { target: root; property: "opacity"; to: 1; duration: 100; easing.type: Easing.OutQuad }
        PauseAnimation { duration: 100 }
        NumberAnimation { target: root; property: "reveal"; to: 1; duration: 230; easing.type: Easing.OutCubic }
    }
    SequentialAnimation {
        id: closing
        NumberAnimation { target: root; property: "reveal"; to: 0; duration: 180; easing.type: Easing.InOutCubic }
        NumberAnimation { target: root; property: "opacity"; to: 0; duration: 140; easing.type: Easing.InQuad }
    }
    Rectangle {
        id: pill
        objectName: "gazePill"
        width: root.diameter + (root.expandedWidth - root.diameter) * root.reveal
        height: root.diameter
        x: root.edge === "left" ? 4 : root.edge === "right" ? root.width - width - 4 : (root.width - width) / 2
        y: (root.height - height) / 2
        radius: height / 2
        color: "#ee18232d"
        border.width: 1
        border.color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.48)
        antialiasing: true
        clip: true

        Item {
            id: graphic
            objectName: "gazeIcon"
            width: 32; height: 32
            x: root.edge === "right" ? pill.width - (root.diameter + width) / 2 : (root.diameter - width) / 2
            anchors.verticalCenter: parent.verticalCenter
            Canvas {
                id: track
                anchors.fill: parent
                onPaint: {
                    const c = getContext("2d"); c.reset();
                    c.strokeStyle = Qt.rgba(root.accent.r,root.accent.g,root.accent.b,0.22);
                    c.lineWidth = 2; c.beginPath(); c.arc(width/2,height/2,width/2-3,0,Math.PI*2); c.stroke();
                }
                Connections { target: root; function onAccentChanged() { track.requestPaint(); } }
            }
            Canvas {
                id: sweep
                anchors.fill: parent
                onPaint: {
                    const c = getContext("2d"); c.reset();
                    if (!root.scanning) return;
                    c.strokeStyle = root.accent; c.lineWidth = 2.8; c.lineCap = "round";
                    c.beginPath(); c.arc(width/2,height/2,width/2-3,-Math.PI/2,root.shownPhase === "analyzing" ? Math.PI/2 : Math.PI/8); c.stroke();
                }
                Connections {
                    target: root
                    function onShownPhaseChanged() { sweep.requestPaint(); }
                    function onAccentChanged() { sweep.requestPaint(); }
                }
                NumberAnimation on rotation {
                    from: 0; to: 360
                    duration: root.shownPhase === "analyzing" ? 760 : 1350
                    loops: Animation.Infinite
                    running: root.visible && root.opacity > 0 && root.scanning
                }
            }
            Canvas {
                id: face
                anchors.centerIn: parent
                width: 20; height: 20
                onPaint: {
                    const c = getContext("2d"); c.reset();
                    c.strokeStyle = root.matched ? root.accent : "#f5f8fc";
                    c.lineWidth = root.matched ? 2.2 : 1.6; c.lineCap = "round"; c.lineJoin = "round";
                    c.beginPath();
                    if (root.matched) {
                        c.moveTo(4,10); c.lineTo(8,14); c.lineTo(17,5); c.stroke(); return;
                    }
                    c.moveTo(2,7); c.lineTo(2,2); c.lineTo(7,2);
                    c.moveTo(13,2); c.lineTo(18,2); c.lineTo(18,7);
                    c.moveTo(2,13); c.lineTo(2,18); c.lineTo(7,18);
                    c.moveTo(13,18); c.lineTo(18,18); c.lineTo(18,13); c.stroke();
                    c.fillStyle = "#f5f8fc"; c.beginPath(); c.arc(6.7,8,1,0,Math.PI*2); c.arc(13.3,8,1,0,Math.PI*2); c.fill();
                    c.beginPath(); c.moveTo(7,13); c.quadraticCurveTo(10,15,13,13); c.stroke();
                }
                Connections { target: root; function onShownPhaseChanged() { face.requestPaint(); } }
            }
        }
        Text {
            id: label
            objectName: "gazeLabel"
            x: root.edge === "right" ? 12 : root.diameter + 2
            width: Math.max(0, pill.width - root.diameter - 12)
            anchors.verticalCenter: parent.verticalCenter
            opacity: Math.max(0, Math.min(1, (root.reveal - 0.23) / 0.65))
            text: root.caption
            font.pixelSize: 13
            font.weight: Font.Medium
            color: "#f4f8fc"
            elide: Text.ElideRight
            textFormat: Text.PlainText
        }
    }
}
