import QtQuick

// A press commits once on release. The containing Flickable owns all wheel input.
Item {
  id: slider
  required property real minimum
  required property real maximum
  required property real step
  required property real value
  required property color ink
  required property color accent
  property real diameter: 14
  readonly property bool dragging: pointer.pressed
  readonly property real liveValue: dragging ? valueAt(pointer.mouseX) : value
  readonly property real fraction: Math.min(1, Math.max(0, (liveValue-minimum) / Math.max(1, maximum-minimum)))
  signal committed(real next)
  implicitHeight: diameter * 1.8
  function valueAt(x) {
    var p = Math.min(1, Math.max(0, (x-diameter/2)/Math.max(1, width-diameter)))
    if (LayoutMirroring.enabled) p = 1-p
    return Math.min(maximum, minimum + Math.round(p*(maximum-minimum)/step)*step)
  }
  Rectangle {
    id: track
    height: Math.max(3, Math.round(slider.diameter / 4))
    width: parent.width - slider.diameter
    anchors.centerIn: parent
    radius: height/2
    color: Qt.alpha(slider.ink, 0.18)
    Rectangle {
      anchors.left: parent.left
      width: slider.fraction * parent.width
      height: parent.height
      radius: parent.radius
      color: slider.accent
    }
  }
  Rectangle {
    x: (LayoutMirroring.enabled ? 1-slider.fraction : slider.fraction) * track.width
    anchors.verticalCenter: parent.verticalCenter
    width: slider.diameter
    height: width
    radius: width/2
    color: slider.dragging ? slider.accent : slider.ink
    border.width: 1
    border.color: Qt.alpha(slider.ink, 0.3)
  }
  MouseArea {
    id: pointer
    anchors.fill: parent
    acceptedButtons: Qt.LeftButton
    cursorShape: Qt.PointingHandCursor
    onReleased: mouse => {
      const next = slider.valueAt(mouse.x)
      if (next !== slider.value) slider.committed(next)
    }
  }
}
