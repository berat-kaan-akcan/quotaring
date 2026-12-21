import QtQuick

// Concentric quota gauge: single ring for one-window providers, or outer (5h) + inner (weekly)
// arcs for two-window providers. Values are 0–100; a negative value draws only the track.
Item {
    id: gauge
    property real outer: -1
    property real inner: -1
    property string outerTag
    property string innerTag
    property color outerColor
    property color innerColor
    property color track
    property color tagBackground
    property string centerText: "—"
    property string label: ""   // which limit the number is: "5 saat"
    property string subText: "" // "kalan" / "kullanılan"
    property color textColor
    property color subColor
    property int highlight: -1  // 0 outer, 1 inner: the other ring fades
    readonly property int hoverRing: area.ring
    readonly property bool dual: inner >= 0
    readonly property real lw: width * (dual ? 0.076 : 0.092)
    readonly property real gap: lw * 0.9
    readonly property real outerRadius: width / 2 - lw / 2 - 2
    readonly property real innerRadius: outerRadius - lw - gap

    // Animated copies, so the arcs sweep in when the popup opens or a value changes.
    property real shownOuter: Math.max(0, outer)
    property real shownInner: Math.max(0, inner)
    Behavior on shownOuter { NumberAnimation { duration: 560; easing.type: Easing.OutCubic } }
    Behavior on shownInner { NumberAnimation { duration: 660; easing.type: Easing.OutCubic } }

    function sweep() {
        shownOuter = 0;
        shownInner = 0;
        shownOuter = Qt.binding(() => Math.max(0, outer));
        shownInner = Qt.binding(() => Math.max(0, inner));
    }

    Canvas {
        id: art
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d");
            ctx.reset();
            const c = width / 2;
            const rings = [[gauge.outerRadius, gauge.outer, gauge.shownOuter, gauge.outerColor, 0]];
            if (gauge.dual)
                rings.push([gauge.innerRadius, gauge.inner, gauge.shownInner, gauge.innerColor, 1]);
            ctx.lineWidth = gauge.lw;
            ctx.lineCap = "round";
            for (const [r, raw, value, tone, index] of rings) {
                const faded = gauge.highlight >= 0 && gauge.highlight !== index;
                ctx.globalAlpha = faded ? 0.22 : 1;
                ctx.strokeStyle = gauge.track;
                ctx.beginPath();
                ctx.arc(c, c, r, 0, 2 * Math.PI);
                ctx.stroke();
                if (raw > 0 && value > 0) {
                    ctx.strokeStyle = tone;
                    ctx.beginPath();
                    ctx.arc(c, c, r, -Math.PI / 2, -Math.PI / 2 + 2 * Math.PI * Math.min(1, value / 100));
                    ctx.stroke();
                }
            }
        }
    }
    onShownOuterChanged: art.requestPaint()
    onShownInnerChanged: art.requestPaint()
    onOuterColorChanged: art.requestPaint()
    onInnerColorChanged: art.requestPaint()
    onTrackChanged: art.requestPaint()
    onInnerChanged: art.requestPaint()
    onHighlightChanged: art.requestPaint()
    onWidthChanged: art.requestPaint()

    // Tags sit on each ring's start when there are two rings; a single ring names its limit in the middle.
    Repeater {
        model: gauge.dual ? [0, 1] : []
        delegate: Rectangle {
            required property int modelData
            readonly property real r: modelData === 0 ? gauge.outerRadius : gauge.innerRadius
            readonly property color tone: modelData === 0 ? gauge.outerColor : gauge.innerColor
            x: gauge.width / 2 - width / 2
            y: gauge.height / 2 - r - height / 2
            width: Math.max(height, tag.implicitWidth + 7)
            height: gauge.lw + 4
            radius: height / 2
            color: gauge.tagBackground
            border.width: 1
            border.color: Qt.alpha(tone, 0.35)
            opacity: gauge.highlight >= 0 && gauge.highlight !== modelData ? 0.3 : 1
            Behavior on opacity { NumberAnimation { duration: 120 } }
            Text {
                id: tag
                anchors.centerIn: parent
                text: parent.modelData === 0 ? gauge.outerTag : gauge.innerTag
                color: parent.tone
                font.pixelSize: Math.max(8, gauge.lw * 0.98)
                font.weight: Font.Bold
            }
        }
    }

    Column {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: gauge.dual ? -1 : 0  // up a little: the last line needs the wider part
        spacing: -1
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            text: gauge.centerText
            color: gauge.textColor
            font.pixelSize: gauge.width * (gauge.centerText.length > 4 ? 0.14 : (gauge.dual ? 0.175 : 0.21))
            font.weight: Font.Bold
            font.features: { "tnum": 1 }
        }
        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: gauge.label !== ""
            // Inside the inner ring: long names shrink a little, then elide.
            width: Math.min(implicitWidth, 2 * ((gauge.dual ? gauge.innerRadius : gauge.outerRadius) - gauge.lw) - 6)
            horizontalAlignment: Text.AlignHCenter
            text: gauge.label
            textFormat: Text.PlainText
            color: gauge.textColor
            opacity: 0.82
            font.pixelSize: gauge.width * 0.084
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: gauge.width * 0.068
            elide: Text.ElideRight
            font.weight: Font.DemiBold
        }
        Text {
            objectName: "ringSubText"
            anchors.horizontalCenter: parent.horizontalCenter
            visible: gauge.subText !== ""
            // Sits lower inside the circle, where the chord is narrower than the diameter.
            width: Math.min(implicitWidth, 2 * ((gauge.dual ? gauge.innerRadius : gauge.outerRadius) - gauge.lw) - 12)
            horizontalAlignment: Text.AlignHCenter
            text: gauge.subText
            textFormat: Text.PlainText
            color: gauge.subColor
            font.pixelSize: gauge.width * 0.078
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: gauge.width * 0.068
            elide: Text.ElideRight
        }
    }

    // Which ring is under the mouse, by distance from the centre.
    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        property int ring: -1
        function pick(mx, my) {
            const d = Math.hypot(mx - width / 2, my - height / 2);
            if (Math.abs(d - gauge.outerRadius) <= gauge.lw * 0.95) return 0;
            if (gauge.dual && Math.abs(d - gauge.innerRadius) <= gauge.lw * 0.95) return 1;
            return -1;
        }
        onPositionChanged: mouse => ring = pick(mouse.x, mouse.y)
        onExited: ring = -1
    }
}
