import QtQuick
import Quickshell
import qs.Commons as Commons

ShellRoot {
  id: lab
  property var widget
  property int index: 0
  FloatingWindow {
    implicitWidth: 700
    implicitHeight: 40
    color: Commons.Color.background
    Item { id: host; width: 40; height: 32; anchors.centerIn: parent }
  }
  Timer {
    running: true
    repeat: true
    interval: 1150
    onTriggered: {
      if (!lab.widget) {
        const c = Qt.createComponent("file://" + Quickshell.env("SOURCE") + "/Broadcast.qml")
        if (c.status !== Component.Ready) { console.error(c.errorString()); Qt.quit(); return }
        lab.widget = c.createObject(host, {height:32})
        lab.widget.open()
        return
      }
      const w = lab.widget
      var pages = w.pages
      if (lab.index === 0 && !w.loaded) return
      if (lab.index === 0 && !w.alive) { console.error("No state",w.warning,w.generation,w.loaded); Qt.quit(); return }
      if (lab.index === 0) {
        const mode = w.controls.find(s => s.id === "effect.background.mode")
        if (w.backgroundSelection(mode, "/saved.jpg") !== "") console.error("stale replacement")
        w.replaceBackground(mode, "")
        if (w.busy) console.error("cleared blur")
        if (!w.addOns.some(s => s.key === "vfx")) console.error("missing install action")
      }
      if (lab.index === 3 && w.destination !== "17") console.error("output selection")
      if (lab.index === 4) {
        if (!w.report.sdks) return
        const [vfx, afx, ar] = w.report.sdks
        if (!w.needsUpdate(vfx) || w.needsUpdate(afx) || w.needsUpdate(ar) ||
            w.needsUpdate(Object.assign({}, vfx, {online:false})) || w.stateText(afx) !== "Up to date")
          console.error("update visibility")
      }
      if (lab.index === 3) {
        w.playbackEffect = "rnnoise"
        w.toggleSpeakers()
      }
      if (lab.index === 4) {
        if (!w.tasks.includes("Speakers")) console.error("speaker job")
        else w.toggleSpeakers()
      }
      if (lab.index < pages.length) {
        Quickshell.execDetached(["grim",Quickshell.env("OUT") + "/" + pages[lab.index] + ".png"])
        later.restart()
      } else if (lab.index === 5) {
        if (w.tasks) console.error("speaker stop")
        w.page = "camera"
        w.previewing = true
        w.change(w.dataView.controls[0], -15)
      } else if (lab.index === 6) {
        if (!w.frame) console.error("preview frame")
        if (!w.fault.includes("Rejected") || !w.previewing) console.error("write or preview")
        Quickshell.execDetached(["grim",Quickshell.env("OUT") + "/preview.png"])
        closePreview.restart()
        Quickshell.execDetached(["touch",Quickshell.env("HOME") + "/offline"])
      } else if (lab.index === 7) {
        Quickshell.execDetached(["bash","-c","if ! kill -0 $(cat ~/preview) 2>/dev/null; then touch ~/released; fi"])
        if (w.previewing || w.frame) console.error("preview still open")
        w.open()
      } else {
        if (w.alive || w.page !== "setup" || !w.warning) console.error("offline")
        else console.log("TEST OK")
        Qt.quit()
      }
      lab.index++
    }
  }
  Timer { id: closePreview; interval: 300; onTriggered: lab.widget.close() }
  Timer { id: later; interval: 180; onTriggered: if (lab.index < lab.widget.pages.length) lab.widget.page = lab.widget.pages[lab.index] }
}
