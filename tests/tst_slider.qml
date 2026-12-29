import QtQuick
import QtTest
import ".."

TestCase {
  name: "DragSlider"
  when: windowShown
  visible: true
  width: 320
  height: 240
  Flickable {
    id: view
    anchors.fill: parent
    contentHeight: 900
    boundsBehavior: Flickable.StopAtBounds
    DragSlider {
      id: slider
      y: 80
      width: 300
      minimum: -90
      maximum: 90
      step: 5
      value: 0
      ink: "white"
      accent: "blue"
    }
  }
  SignalSpy { id: spy; target: slider; signalName: "committed" }
  function test_wheel_and_drag() {
    mouseWheel(slider, 230, 10, 0, -120)
    tryVerify(() => view.contentY > 0)
    tryVerify(() => !view.moving)
    compare(slider.value, 0)
    compare(spy.count, 0)
    view.contentY = 0
    mousePress(slider, 150, 10)
    mouseMove(slider, 222, 10)
    compare(slider.liveValue, 45)
    compare(spy.count, 0)
    mouseRelease(slider, 222, 10)
    compare(spy.count, 1)
    compare(spy.signalArguments[0][0], 45)
    compare(slider.liveValue, 0)
  }
}
