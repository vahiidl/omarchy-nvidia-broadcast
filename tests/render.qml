import QtQuick
import Quickshell
import qs.Commons as Commons
import qs.Ui

ShellRoot {
  id: lab
  PluginBarApi {
    id: testBar
    pluginId: "vahid.nvidia-broadcast"
    moduleName: pluginId
    barSize: 26
    fontFamily: Commons.Style.fontFamily
    barForeground: Commons.Color.foreground
    urgent: Commons.Color.urgent
  }
  property var widget
  property int index: 0
  property int seq: 0
  property int session: 0
  function lookup(parent, name, key) {
    if (parent[key || "objectName"] === name) return parent
    for (const child of parent.children) {
      const match = lookup(child, name, key)
      if (match) return match
    }
    return null
  }
  function checkTheme(w) {
    // Change the isolated shell's theme while the panel stays open.
    const title = lookup(w.panelBody, w.t("title"), "text")
    const hint = lookup(w.panelBody, w.t("unofficial"), "text")
    const label = lookup(w.panelBody, "Blur strength", "text")
    const caption = lookup(w.panelBody, "Video", "text")
    if (!title || !hint || !label || !caption) {
      console.error("missing text for theme test")
      return
    }
    const original = title.color
    const originalSize = title.font.pixelSize
    Commons.Color.loadUserShell(`
      [font]
      title = 19
      body = 15
      body-small = 13
      caption = 11
      [popups]
      text = "#a19bed"
    `)
    if (!Qt.colorEqual(title.color, "#a19bed") || title.font.pixelSize !== 19 ||
        hint.font.pixelSize !== 13 || label.font.pixelSize !== 15 || caption.font.pixelSize !== 11)
      console.error("theme override did not reach panel text")
    Commons.Color.loadUserShell("")
    if (!Qt.colorEqual(title.color, original) || title.font.pixelSize !== originalSize)
      console.error("theme did not restore")
  }
  FloatingWindow {
    implicitWidth: 700
    implicitHeight: 40
    color: Commons.Color.background
    Item { id: host; width: 40; height: 32; anchors.centerIn: parent }
  }
  Timer {
    id: steps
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
        lab.checkTheme(w)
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
        if (!w.canBuildUpdate(vfx) || w.canBuildUpdate(Object.assign({}, vfx, {pinnedComparison:"equal"})))
          console.error("recipe update eligibility")
        if (w.installedAhead(afx) ||
            !w.installedAhead(Object.assign({}, afx, {online:false, pinnedComparison:"newer"})))
          console.error("newer installed SDK")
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
        w.startPreview()
        w.change(w.dataView.controls[0], -15)
      } else if (lab.index === 6) {
        if (!w.frame) console.error("preview frame")
        if (!w.fault.includes("Rejected") || !w.previewing) console.error("write or preview")
        Quickshell.execDetached(["grim",Quickshell.env("OUT") + "/preview.png"])
        lab.seq = w.lastSequence
        lab.session = w.previewSession
        w.page = "tune"
      } else if (lab.index === 7) {
        if (w.lastSequence <= lab.seq || !w.previewing) console.error("preview lost on tuning")
        const scroll = lab.lookup(w.panelBody, "settingsScroll")
        const screen = lab.lookup(w.panelBody, "previewSurface")
        const y = screen.mapToItem(w.panelBody,0,0).y
        scroll.contentY = Math.max(0, scroll.contentHeight - scroll.height)
        if (!scroll.contentY || !screen.visible || screen.height < 50 || y !== screen.mapToItem(w.panelBody,0,0).y ||
            y + screen.height > scroll.y) console.error("pinned preview")
        captureTune.restart()
        // Run longer than the watchdog with successive valid frames.
        if (Quickshell.env("HOLD_PREVIEW") === "1") {
          running = false
          longRun.restart()
        }
      } else if (lab.index === 8) {
        w.page = "mic"
      } else if (lab.index === 9) {
        if (!w.previewing || !w.frame || w.previewSession !== lab.session) console.error("preview lost on mic")
        w.page = "camera"
        w.stop()
        w.startPreview()
        if (w.frame || w.previewing || !w.previewBusy) console.error("restarted before release")
      } else if (lab.index === 10) {
        if (w.previewBusy) console.error("lease never released")
        w.startPreview()
      } else if (lab.index === 11) {
        if (!w.previewing || !w.frame || w.previewSession !== lab.session + 1) console.error("restart")
        closePreview.restart()
        Quickshell.execDetached(["touch",Quickshell.env("HOME") + "/offline"])
      } else if (lab.index === 12) {
        Quickshell.execDetached(["bash","-c","if ! kill -0 $(cat ~/preview) 2>/dev/null; then touch ~/released; fi"])
        if (w.previewing || w.frame) console.error("preview still open")
        w.open()
      } else if (lab.index === 13) {
        if (w.alive || w.page !== "setup" || !w.warning) console.error("offline")
        w.close()
        w.bar = testBar
        const share = w.data.find(o => o.objectName === "transparentCamera")
        // Exercise the real indicator without opening a device.
        share.command = ["sleep", "8"]
        share.running = true
      } else if (lab.index === 14) {
        const button = lab.lookup(w, "broadcastButton")
        if (!button.active || button.labelText !== "LIVE" || !button.text) console.error("live label")
        testBar.vertical = true
      } else {
        const button = lab.lookup(w, "broadcastButton")
        if (!button.vertical || button.labelText || !button.text || !button.tooltipText.includes("Alpha") ||
            button.implicitWidth > testBar.barSize) console.error("vertical live indicator")
        w.data.find(o => o.objectName === "transparentCamera").running = false
        console.log("TEST OK")
        Qt.quit()
      }
      lab.index++
    }
  }
  Timer {
    id: longRun
    interval: 13000
    onTriggered: {
      if (!lab.widget.previewing || lab.widget.lastSequence <= lab.seq) console.error("preview timed out")
      steps.start()
    }
  }
  Timer { id: captureTune; interval: 240; onTriggered: Quickshell.execDetached(["grim",Quickshell.env("OUT") + "/tune-preview.png"]) }
  Timer { id: closePreview; interval: 300; onTriggered: lab.widget.close() }
  Timer { id: later; interval: 180; onTriggered: if (lab.index < lab.widget.pages.length) lab.widget.page = lab.widget.pages[lab.index] }
}
