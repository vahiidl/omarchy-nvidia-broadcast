pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Panel {
  id: root
  moduleName: "vahid.nvidia-broadcast"
  ipcTarget: moduleName
  manageIpc: false
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
  function t(key, fallback) { return strings.t(key, fallback) }
  function local(name) { return decodeURIComponent(String(Qt.resolvedUrl(name)).replace(/^file:\/\//, "")) }
  function safe(label) { return String(label || "").slice(0, 180).replace(/</g, "‹").replace(/>/g, "›") }
  function options(list) {
    return (list || []).slice(0, 200).map(o => ({value: String(o.value), label: safe(o.label)}))
  }
  // Omarchy declares these token groups as QtObject. Their members are
  // resolved at runtime and stay bound when the theme changes.
  readonly property var popupColors: Commons.Color.popups
  readonly property var fonts: Style.font
  readonly property color ink: popupColors.text
  readonly property color accent: Commons.Color.accent
  readonly property string cli: "omarchy-broadcast"
  readonly property var pages: ["camera", "mic", "tune", "tools", "setup"]
  property string page: "camera"
  property var dataView: ({})
  property var report: ({})
  property string fault: ""
  property bool dragging: false
  property bool previewing: false
  property bool previewBusy: false
  property int previewSession: 0
  property double lastSequence: -1
  readonly property bool canPreview: opened && ready && !previewBusy && !!snap.enabled &&
      !snap.error && !!snap.active_camera && snap.interface_revision >= 5
  property string frame: ""
  property int generation: 0
  property bool pending: false
  property bool loaded: false
  property var controls: []
  property string previewCamera: ""
  readonly property bool ready: loaded && !busy
  readonly property var snap: dataView.snapshot || ({})
  readonly property var mic: snap.mic || ({})
  readonly property bool alive: !!snap.state
  readonly property bool busy: writer.running || pending
  property string tuning: "picture"
  property bool advanced: false
  property double checkedAt: 0
  readonly property var tuningTabs: ["picture","framing","exposure","output"].filter(k => controls.some(s => s.category === k))
  readonly property var items: controls.filter(s => {
    if (s.page !== page || s.needsInstall || s.disabled_kind === "other_provider") return false
    if (page === "tune") return s.category === tuning
    if (s.disabled_kind === "parent_off" && !s.enabled) return false
    return true
  })
  readonly property var addOns: (dataView.addOns || []).filter(a => a.page === page)
  function stateText(component) {
    if (!component.installed) return ""
    if (!component.target || (!component.online && component.key)) {
      return t(report.checked ? "checkFailed" : "unchecked")
    }
    return ["update","rebuild"].includes(component.comparison) ?
        t(component.comparison).arg(component.target) :
        t(({equal:"current",newer:"newer"})[component.comparison] || "checkFailed")
  }
  function needsUpdate(component) {
    return !!component.installed && (!!component.online || !component.key) &&
        ["update","rebuild"].includes(component.comparison)
  }
  function canBuildUpdate(sdk) {
    return needsUpdate(sdk) && ["update", "rebuild"].includes(sdk.pinnedComparison)
  }
  function installedAhead(sdk) {
    return !!sdk.installed && sdk.pinnedComparison === "newer"
  }
  function backgroundSelection(mode, saved) {
    return mode.value === "replace" ? (saved || t("custom")) : ""
  }
  function replaceBackground(mode, path) {
    if (!ready || !mode.enabled) return
    if (!path) {
      if (mode.value === "replace") change(mode, "none")
    } else if (mode.value !== "replace" || path !== snap.background_image) {
      write([cli, "effect", "replace", "--image", path])
    }
  }
  readonly property string summary: t("state").arg(snap.state || "—").arg(mic.state || "—")
  readonly property string warning: [fault, dataView.error, snap.error, snap.warning, mic.error].filter(Boolean).join("\n").slice(0, 600)

  function refresh() {
    if (reader.running || writer.running || dragging) return
    reader.ticket = generation
    reader.running = true
  }
  function diagnose(force) {
    if (doctor.running) return
    var versions = report.versions || {}
    var args = []
    if (force || (setting("checkUpdates", true) && alive && Date.now()-checkedAt > 900000)) {
      args = ["--online"]
    } else if (checkedAt) {
      args = ["base","vfx","afx","ar"].map(k => versions[k] || "-")
    }
    doctor.command = ["python3", "-B", local("broadcast.py"), "doctor"].concat(args)
    doctor.running = true
  }
  function write(args) {
    if (busy) return false
    generation++
    pending = true
    fault = ""
    writer.command = ["timeout", "35"].concat(args)
    writer.running = true
    return true
  }
  function change(s, value) {
    if (!ready || !s.enabled) return
    var args = [cli, s.config ? "config" : "settings", "set"]
    if (s.camera) args.push("--camera=" + s.camera)
    args.push("--", s.id, String(value))
    write(args)
  }
  property bool refreshModules: false
  readonly property bool canRestart: ready && alive && !alpha.running && !previewBusy && !snap.consumers && !mic.consumers
  function restart() {
    if (!canRestart) return false
    refreshModules = true
    return write(["systemctl", "--user", "try-restart", "omarchy-broadcastd", "omarchy-broadcast-mic", "omarchy-broadcast-audiod"])
  }
  function terminal(args) {
    root.close()
    Quickshell.execDetached(["omarchy", "launch", "terminal", "-e"].concat(args))
  }
  function setup(key, args) {
    if (["base","vfx","afx","ar"].includes(key))
      terminal(["python3", "-B", local("setup.py"), key].concat(args || []))
  }
  function link(url) { Quickshell.execDetached(["xdg-open", url]) }
  function startPreview() {
    if (!canPreview) return
    if (fault === t("previewError")) fault = ""
    previewCamera = snap.active_camera
    previewSession++
    lastSequence = -1
    previewBusy = true
    previewing = true
    watchdog.restart()
    preview.running = true
  }
  function stop() {
    previewing = false
    watchdog.stop()
    frame = ""
    if (previewBusy) {
      releaseGuard.restart()
      if (preview.running) preview.running = false
    }
  }
  function failPreview() {
    if (!previewing) return
    stop()
    fault = t("previewError")
  }
  function sdkLink(key) {
    link("https://catalog.ngc.nvidia.com/orgs/nvidia/" + ({
      vfx:"maxine/resources/vfx_sdk_core", ar:"maxine/resources/ar_sdk_core",
      afx:"teams/maxine/resources/maxine_linux_audio_effects_sdk"
    })[key])
  }

  Component.onCompleted: refresh()
  onOpenedChanged: {
    if (!opened) { stop(); dragging = false; return }
    loaded = false
    generation++
    refresh()
    if (page === "setup") diagnose(false)
    if (page === "tools") devices.running = true
  }
  onPageChanged: {
    dragging = false
    if (opened && page === "tools") devices.running = true
    if (opened && page === "setup") diagnose(false)
  }
  onSnapChanged: if (previewing && (!snap.enabled || snap.error || !snap.active_camera ||
                              snap.active_camera !== previewCamera)) stop()

  Process {
    id: reader
    property int ticket
    command: ["python3", "-B", root.local("broadcast.py"), "view"]
    stdout: StdioCollector { id: viewOutput; waitForEnd: true }
    onExited: function(code) {
      if (ticket !== root.generation || root.dragging) { settle.restart(); return }
      var next
      try { if (!code) next = JSON.parse(viewOutput.text) } catch (e) {}
      if (!next) next = {error: root.t("error")}
      if (JSON.stringify(root.controls) !== JSON.stringify(next.controls || [])) root.controls = next.controls || []
      if (JSON.stringify(root.dataView) !== JSON.stringify(next)) root.dataView = next
      if (!root.tuningTabs.includes(root.tuning)) root.tuning = root.tuningTabs[0] || "picture"
      root.loaded = true
      root.pending = false
      if (root.refreshModules && next.snapshot && !doctor.running) {
        root.refreshModules = false
        if (root.opened && root.page === "setup") root.diagnose(false)
      }
      if (!next.snapshot && !["setup","tools"].includes(root.page)) root.page = "setup"
      else if (root.opened && root.page === "setup" && !root.report.sdks && !doctor.running) root.diagnose(false)
    }
  }
  Process {
    id: doctor
    stdout: StdioCollector { id: reportOutput; waitForEnd: true }
    onExited: function(code) {
      try {
        root.report = JSON.parse(reportOutput.text)
        if (doctor.command.includes("--online")) root.checkedAt = Date.now()
      }
      catch (e) { root.report = {error: root.t("error")} }
    }
  }
  Process {
    id: writer
    stderr: StdioCollector { id: problem; waitForEnd: true }
    onExited: function(code) {
      if (code) root.refreshModules = false
      if (code) root.fault = String(problem.text).trim().slice(-240) || root.t("error")
      settle.restart()
    }
  }
  Timer { id: settle; interval: 220; onTriggered: root.refresh() }
  Timer {
    running: root.opened
    interval: 1000 * Math.min(120, Math.max(2, parseInt(root.setting("refreshIntervalSec", 5)) || 5))
    repeat: true
    onTriggered: root.refresh()
  }

  Process {
    id: preview
    command: [root.cli, "preview", "--json"]
    stdout: SplitParser {
      onRead: function(line) {
        if (!root.previewing || !root.opened) return
        var event
        try { event = JSON.parse(line) } catch (e) { return }
        if (!event || event.v !== 1) return
        if (event.type === "error" || event.active === false) {
          root.failPreview()
          return
        }
        const expected = Quickshell.env("XDG_RUNTIME_DIR") + "/omarchy-broadcast/preview.jpg"
        if (event.type !== "frame" || event.path !== expected ||
            !Number.isSafeInteger(event.seq) || event.seq <= root.lastSequence) return
        root.lastSequence = event.seq
        root.frame = "file://" + expected + "?session=" + root.previewSession + "&seq=" + event.seq
      }
    }
    onExited: {
      if (root.previewing) root.failPreview()
      releaseGuard.stop()
      root.previewBusy = false
    }
  }

  Timer {
    id: releaseGuard
    interval: 1800
    onTriggered: {
      if (!root.previewBusy || root.previewing) return
      if (preview.processId > 0) preview.signal(9)
      else root.previewBusy = false
    }
  }
  Timer {
    id: watchdog
    interval: 12000
    onTriggered: root.failPreview()
  }

  property var outputs: []
  property string destination: ""
  property string playbackEffect: "denoiser"
  property string fileEffect: "cpu"
  readonly property var voiceOptions: ["denoiser","dereverb","dereverb_denoiser"]
  readonly property string tasks: [alpha.running ? t("alphaLive") : "", speakers.running ? t("speakers") : "", recording.running ? t("exporting") : ""].filter(Boolean).join("  ·  ")
  function effects(keys) { return keys.map(k => ({value:k,label:t("media." + k)})) }

  Process {
    id: devices
    command: ["python3","-B",root.local("media.py"),"devices"]
    stdout: StdioCollector { id: destinations; waitForEnd: true }
    onExited: function(code) {
      var rows = []
      try { if (!code) rows = root.options(JSON.parse(destinations.text)) } catch (e) {}
      root.outputs = rows
      if (!speakers.running && !rows.some(o => o.value === root.destination))
        root.destination = rows.length ? rows[0].value : ""
    }
  }

  component MediaJob: Process {
    id: job
    property string message: ""
    property string detail: ""
    property bool cancelled: false
    property bool failed: false
    function launch(args) {
      if (running) return
      message = detail = ""
      failed = cancelled = false
      command = ["python3","-B",root.local("media.py")].concat(args)
      running = true
    }
    function cancel() {
      cancelled = true
      running = false
    }
    stdout: SplitParser { onRead: line => job.message = root.safe(line) }
    stderr: SplitParser { onRead: line => { if (line.trim()) job.detail = root.safe(line) } }
    onExited: function(code) {
      failed = !cancelled && code !== 0
      if (failed) message = detail || root.t("error")
      else if (cancelled) message = ""
    }
  }
  function toggleSpeakers() {
    if (speakers.running) speakers.cancel()
    else if (destination) speakers.launch(["speakers","--target",destination,"--effect",playbackEffect])
  }

  MediaJob { id: speakers }
  MediaJob { id: recording }
  MediaJob { id: alpha; objectName: "transparentCamera" }

  Commons.ShellIpc {
    target: root.ipcTarget
    function open(): void { root.open() }
    function close(): void { root.close() }
    function toggle(): void { root.toggle() }
    function restart(): string { return root.restart() ? "requested" : "busy" }
    function status(): string { return "0.2.2 " + root.summary + (root.tasks ? " · " + root.tasks : "") + (root.warning ? " · check panel" : "") }
  }

  Component {
    id: waveform
    Item {
      width: 14
      height: 14
      Repeater {
        model: [4, 10, 6, 14, 4]
        Rectangle {
          required property int index
          required property int modelData
          x: index * 3
          width: 2
          height: modelData
          anchors.verticalCenter: parent.verticalCenter
          color: button.active ? button.activeColor : button.foreground
        }
      }
    }
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    // A horizontal LIVE label extends beyond narrow side bars.
    objectName: "broadcastButton"
    iconComponent: alpha.running ? null : waveform
    text: alpha.running ? "󰻒" : ""
    labelText: alpha.running && !button.vertical ? root.t("live") : ""
    tooltipText: root.tasks || root.t("title")
    active: !!root.tasks || root.warning !== ""
    onPressed: root.toggle()
  }

  readonly property var panelBody: panel.loadedContent
  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: panel.loadedContent
    contentWidth: panel.fittedContentWidth(Style.space(405))
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight, Style.space(650))
    content: PanelKeyCatcher {
      id: body
      implicitHeight: Style.space(625)
      anchors.fill: parent
      onCloseRequested: root.close()
      onTabRequested: direction => root.switchPanel(direction)
      onMoveRequested: function(dx,dy) {
        if (dx) root.page = root.pages[(root.pages.indexOf(root.page) + dx + root.pages.length) % root.pages.length]
        if (dy) scroll.contentY = Math.max(0,Math.min(scroll.contentHeight-scroll.height,scroll.contentY + dy*Style.space(55)))
      }
      Connections {
        target: root
        function onPageChanged() { scroll.contentY = 0 }
        function onTuningChanged() { scroll.contentY = 0 }
      }
      Column {
        id: panelHeader
        width: parent.width
        spacing: Style.space(7)
        RowLayout {
          width: parent.width
          Copy { Layout.fillWidth: true; text: root.t("title"); font.bold: true; font.pixelSize: root.fonts.title }
          Hint { Layout.preferredWidth: implicitWidth; text: root.t("unofficial") }
        }
        Hint { visible: !!root.tasks; text: root.tasks; color: root.accent; opacity: 1 }
        Hint { text: root.loaded ? root.summary : root.t("loading") }
        RowLayout {
          width: parent.width
          spacing: Style.space(4)
          Repeater {
            model: root.pages
            Action {
              required property string modelData
              text: root.t(modelData)
              selected: modelData === root.page
              bordered: false
              horizontalPadding: Style.space(5)
              onClicked: root.page = modelData
            }
          }
        }
        PanelSeparator { foreground: root.ink }
        Action {
          objectName: "previewButton"
          width: parent.width
          visible: root.previewBusy || (root.alive && ["camera","tune"].includes(root.page))
          enabled: root.previewing || root.canPreview
          selected: root.previewing
          text: root.t(root.previewing ? "stop" : root.previewBusy ? "stopping" : "preview")
          onClicked: root.previewing ? root.stop() : root.startPreview()
        }
        Rectangle {
          objectName: "previewSurface"
          width: parent.width
          height: Math.max(0, Math.min(width * 9/16, body.height * 0.32, body.height - Style.space(315)))
          visible: root.previewing
          color: "#101014"
          Image {
            anchors.fill: parent
            source: root.frame
            cache: false
            fillMode: Image.PreserveAspectFit
            // A frame can disappear between notification and decode. The
            // next frame retries, and a frozen or missing feed times out.
            function confirmFrame() {
              if (status === Image.Ready && root.previewing && root.frame) watchdog.restart()
            }
            onSourceChanged: Qt.callLater(confirmFrame)
            onStatusChanged: confirmFrame()
          }
          Hint { anchors.centerIn: parent; width: implicitWidth; color: "white"; text: root.t("waiting"); visible: !root.frame }
        }
        RowLayout {
          visible: root.page === "tune"
          width: parent.width
          spacing: Style.space(4)
          Repeater {
            model: root.tuningTabs
            Action {
              required property string modelData
              text: root.t(modelData)
              selected: modelData === root.tuning
              horizontalPadding: Style.space(4)
              fontSize: root.fonts.bodySmall
              onClicked: root.tuning = modelData
            }
          }
        }
      }
      Rectangle {
        anchors.right: parent.right
        anchors.rightMargin: -Style.space(6)
        visible: scroll.contentHeight > scroll.height
        y: scroll.y + scroll.visibleArea.yPosition * scroll.height
        height: scroll.visibleArea.heightRatio * scroll.height
        width: Style.space(3)
        color: root.ink
        opacity: 0.4
        radius: width/2
      }
      Flickable {
        id: scroll
        objectName: "settingsScroll"
        onHeightChanged: if (height > 0 && contentY > 0) returnToBounds()
        anchors { top: panelHeader.bottom; topMargin: Style.space(10); left: parent.left; right: parent.right; bottom: parent.bottom }
        contentWidth: width
        contentHeight: column.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        Column {
          id: column
          width: scroll.width
          spacing: Style.space(10)
          Hint { visible: !!text; text: root.warning; color: Commons.Color.urgent; opacity: 1 }
          Action {
            width: parent.width
            visible: !["setup","tools"].includes(root.page) && !root.alive
            text: root.t("repair")
            onClicked: root.page = "setup"
          }
          Column {
            width: parent.width
            visible: root.alive && root.page === "camera"
            spacing: Style.space(7)
            Toggle {
              width: parent.width
              label: root.t("power")
              description: root.safe(root.snap.active_camera_name || root.t("noDevice")) + "  ·  " + root.safe(root.snap.output_mode)
              checked: !!root.snap.enabled
              enabled: root.ready
              foreground: root.ink
              onClicked: { root.stop(); root.write([root.cli, checked ? "off" : "on"]) }
            }
            Picker {
              width: parent.width
              visible: options.length > 1
              label: root.t("source")
              current: root.snap.active_camera || ""
              options: (root.snap.cameras || []).map(c => ({value:c.id,label:root.safe(c.name)}))
              enabled: root.ready
              onChanged: value => {
                if (value !== root.snap.active_camera) {
                  root.stop()
                  root.write([root.cli,"camera","--",value])
                }
              }
            }
            Hint {
              visible: !root.controls.some(s => s.id === "effect.privacy" && s.value)
              text: root.t("privacy")
            }
          }
          Column {
            width: parent.width
            visible: root.page === "mic" && root.alive
            spacing: Style.space(8)
            Toggle {
              width: parent.width
              label: root.t("micPower")
              description: root.t("micHint")
              foreground: root.ink
              enabled: !!root.mic.state && root.ready
              checked: !!root.mic.state && root.mic.state !== "off"
              onClicked: root.write([root.cli, "mic", checked ? "off" : "on"])
            }
            Hint {
              visible: !!root.mic.state && root.mic.state !== "off"
              text: root.t("micStatus").arg(root.mic.provider || root.t("raw")).arg(Math.round(root.mic.latency_ms || 0)).arg(root.mic.consumers || 0)
            }
          }
          Hint { visible: root.alive && !["setup","tools"].includes(root.page) && !root.items.length && !root.addOns.length; text: root.t("effects") }
          Repeater {
            model: root.items
            Control { width: column.width }
          }
          Copy {
            visible: root.addOns.length > 0
            text: root.t("additional")
            font.bold: true
            color: root.accent
          }
          Repeater {
            model: root.addOns
            RowLayout {
              id: addition
              required property var modelData
              width: column.width
              spacing: Style.space(12)
              ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: 1
                spacing: Style.space(3)
                Copy { Layout.fillWidth: true; text: root.t(addition.modelData.key); font.bold: true }
                Hint {
                  Layout.fillWidth: true
                  text: addition.modelData.restart ? root.t("restartHint") : addition.modelData.key === "ar" ? root.t("arHint") : addition.modelData.names.join(", ")
                }
              }
              Action {
                Layout.fillWidth: false
                text: root.t(addition.modelData.restart || addition.modelData.extra ? "setup" : "install")
                onClicked: {
                  if (addition.modelData.restart || addition.modelData.extra) root.page = "setup"
                  else root.setup(addition.modelData.key)
                }
              }
            }
          }
          ToolsPage { visible: root.page === "tools"; width: parent.width }
          SetupPage { visible: root.page === "setup"; width: parent.width }
        }
      }
    }
  }

  component Copy: Text {
    width: parent ? parent.width : 0
    textFormat: Text.PlainText
    color: root.ink
    font.family: Style.fontFamily
    font.pixelSize: root.fonts.body
    wrapMode: Text.Wrap
  }
  component Hint: Copy { font.pixelSize: root.fonts.bodySmall; opacity: 0.78 }
  component Action: Button {
    Layout.fillWidth: true
    bordered: true
    foreground: root.ink
    opacity: enabled ? 1 : 0.55
  }

  component Picker: Dropdown {
    id: picker
    required property string current
    showLabel: false
    width: parent.width
    value: current
    // Dropdown assigns its own value on selection. Always restore the
    // authoritative binding, including on rejected or no-op writes.
    function restore() { value = Qt.binding(() => picker.current) }
    onChanged: restore()
  }

  component Control: Column {
    id: row
    required property var modelData
    required property int index
    readonly property var s: modelData
    readonly property bool usable: !!s.enabled && root.ready
    readonly property bool background: s.id === "effect.background.mode"
    readonly property bool groupStart: index === 0 || root.items[index-1]?.group !== s.group
    spacing: Style.space(6)
    Copy {
      visible: row.groupStart && !row.background &&
        row.s.group.toLowerCase() !== row.s.label.split(" (")[0].toLowerCase()
      text: row.s.group
      color: root.accent
      font.bold: true
      font.pixelSize: root.fonts.caption
    }
    Loader {
      width: parent.width
      enabled: row.usable
      opacity: row.s.enabled ? 1 : 0.6
      sourceComponent: row.background ? backdrop : row.s.type === "bool" ? switchControl : row.s.type === "int" ? numeric : choice
    }
    Component {
      id: switchControl
      Toggle {
        label: root.safe(row.s.label.split(" (")[0])
        description: root.safe(row.s.label.includes(" (") ? row.s.label.slice(row.s.label.indexOf(" (")+2).replace(/\)$/, "") : "")
        foreground: root.ink
        checked: row.s.value === true
        onClicked: root.change(row.s, !checked)
      }
    }
    Component {
      id: numeric
      Column {
        spacing: Style.space(2)
        RowLayout {
          width: parent.width
          Copy { Layout.fillWidth: true; text: row.s.label }
          Hint {
            Layout.preferredWidth: implicitWidth
            text: Commons.I18n.formatNumber(slider.liveValue) + (row.s.unit ? " " + row.s.unit : "")
          }
        }
        DragSlider {
          id: slider
          width: parent.width
          diameter: Style.space(14)
          minimum: row.s.min
          maximum: row.s.max
          step: row.s.step || 1
          value: row.s.value
          ink: root.ink
          accent: root.accent
          onDraggingChanged: root.dragging = dragging
          onCommitted: v => root.change(row.s, v)
        }
      }
    }
    Component {
      id: choice
      Column {
        spacing: Style.space(4)
        Copy { text: row.s.label }
        Picker {
          current: String(row.s.value)
          options: root.options(row.s.options)
          onChanged: value => root.change(row.s, value)
        }
      }
    }
    Hint { text: row.s.disabled_reason || row.s.notice || ""; visible: !!text }
    Component {
      id: backdrop
      Column {
        spacing: Style.space(7)
        Copy { text: root.t("gallery"); font.bold: true; color: root.accent }
        Picker {
          visible: row.s.options.some(o => o.value === "replace")
          current: root.backgroundSelection(row.s, root.snap.background_image)
          options: [{value:"", label:root.t("select")}].concat(root.options(root.dataView.gallery))
          onChanged: value => root.replaceBackground(row.s, value)
        }
        Hint { visible: !root.dataView.gallery?.length; text: root.t("empty") }
        Toggle {
          width: parent.width
          visible: row.s.options.some(o => o.value === "blur")
          label: root.t("blur")
          description: row.s.value === "replace" ? root.t("switchBlur") : ""
          checked: row.s.value === "blur"
          foreground: root.ink
          onClicked: root.change(row.s, checked ? "none" : "blur")
        }
      }
    }
  }

  component JobResult: Column {
    required property var job
    visible: !!job.message
    width: parent.width
    spacing: Style.space(4)
    Hint { text: parent.job.message; color: parent.job.failed ? Commons.Color.urgent : root.ink; opacity: 1 }
    Action {
      visible: parent.job.failed && /Setup|SDK/.test(parent.job.message)
      width: parent.width
      text: root.t("repair")
      onClicked: root.page = "setup"
    }
  }

  component ToolsPage: Column {
    spacing: Style.space(8)
    Copy { text: root.t("speakers"); color: root.accent; font.bold: true }
    Hint { text: root.t("speakerHint") }
    RowLayout {
      width: parent.width
      Picker {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        enabled: !speakers.running && root.outputs.length > 0
        current: root.destination || root.t("noOutput")
        options: root.outputs
        onChanged: value => root.destination = value
      }
      Action {
        Layout.fillWidth: false
        enabled: !speakers.running && !devices.running
        text: root.t("rescan")
        onClicked: devices.running = true
      }
    }
    Picker {
      enabled: !speakers.running
      current: root.playbackEffect
      options: root.effects(root.voiceOptions.concat(["rnnoise"]))
      onChanged: value => root.playbackEffect = value
    }
    Action {
      width: parent.width
      enabled: speakers.running || !!root.destination
      text: root.t(speakers.running ? "stopSpeakers" : "startSpeakers")
      onClicked: root.toggleSpeakers()
    }
    JobResult { job: speakers }
    PanelSeparator { foreground: root.ink }
    Copy { text: root.t("recordings"); color: root.accent; font.bold: true }
    Hint { text: root.t("fileHint") }
    Picker {
      enabled: !recording.running
      current: root.fileEffect
      options: root.effects(["cpu","video","alpha","blur"].concat(root.voiceOptions,["studio_voice_low_latency"]))
      onChanged: value => root.fileEffect = value
    }
    Action {
      width: parent.width
      text: root.t(recording.running ? "cancelFile" : "chooseFile")
      onClicked: {
        if (recording.running) recording.cancel()
        else { recording.launch(["file","--effect",root.fileEffect]); root.close() }
      }
    }
    JobResult { job: recording }
    PanelSeparator { foreground: root.ink }
    Copy { text: root.t("alphaCamera"); color: root.accent; font.bold: true }
    Hint { text: root.t("alphaHint") }
    Action {
      width: parent.width
      text: root.t(alpha.running ? "stopAlpha" : root.snap.enabled ? "startAlpha" : "cameraFirst")
      onClicked: {
        if (alpha.running) alpha.cancel()
        else if (!root.snap.enabled) root.page = root.alive ? "camera" : "setup"
        else alpha.launch(["camera"])
      }
    }
    JobResult { job: alpha }
  }

  component SetupPage: Column {
    id: setupPage
    spacing: Style.space(10)
    readonly property var info: root.report
    readonly property var base: info.backend || ({})
    Hint { visible: !!setupPage.info.error; text: setupPage.info.error || "" }
    RowLayout {
      width: parent.width
      ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        spacing: Style.space(3)
        Copy {
          Layout.fillWidth: true
          text: root.t("versions")
          font.bold: true
          color: root.accent
        }
        Hint {
          Layout.fillWidth: true
          text: root.t(doctor.running ? "checking" : !setupPage.info.checked ? "local" :
            Object.values(setupPage.info.versions).every(Boolean) ? "online" : "failed")
        }
      }
      Action {
        Layout.fillWidth: false
        text: root.t("check")
        enabled: !doctor.running
        onClicked: root.diagnose(true)
      }
    }
    Hint { visible: !root.alive; text: root.t("first") }
    Column {
      width: parent.width
      visible: (setupPage.info.sdks || []).some(s => s.restart)
      spacing: Style.space(5)
      Hint { text: root.t("refreshModules") }
      Action {
        width: parent.width
        text: root.t("restart")
        enabled: root.canRestart
        onClicked: root.restart()
      }
    }
    RowLayout {
      width: parent.width
      ColumnLayout {
        Layout.fillWidth: true
        Layout.preferredWidth: 1
        spacing: Style.space(4)
        Copy { Layout.fillWidth: true; text: root.t("base"); font.bold: true }
        Hint {
          Layout.fillWidth: true
          text: setupPage.base.installed ? setupPage.base.installed + "  ·  " + root.stateText(setupPage.base)
                : root.t(setupPage.info.cli ? "externalBackend" : doctor.running ? "checking" : "missingBackend")
        }
      }
      Action {
        Layout.fillWidth: false
        visible: root.needsUpdate(setupPage.base) || setupPage.info.cli === false
        enabled: !doctor.running
        text: root.t(setupPage.info.cli ? "upgrade" : "install")
        onClicked: root.setup("base")
      }
      Action {
        Layout.fillWidth: false
        visible: !!setupPage.info.cli && !root.alive
        text: root.t("start")
        enabled: root.ready
        onClicked: if (root.write([root.cli, "start"])) root.refreshModules = true
      }
    }
    Repeater {
      model: setupPage.info.sdks || []
      Column {
        id: card
        required property var modelData
        readonly property var sdk: modelData
        readonly property bool update: root.canBuildUpdate(sdk)
        readonly property bool ahead: root.installedAhead(sdk)
        readonly property bool newerRecipe: ahead || (root.needsUpdate(sdk) && sdk.target !== sdk.pinned)
        readonly property bool missing: !sdk.installed && !!root.report.packages && sdk.module !== "available"
        readonly property bool repair: !sdk.restart && !!sdk.installed && ["absent","unavailable"].includes(sdk.module)
        readonly property bool extra: !sdk.restart && !!sdk.installed && sdk.module === "available" && sdk.missing.length > 0
        width: parent.width
        spacing: Style.space(7)
        PanelSeparator { foreground: root.ink }
        RowLayout {
          width: parent.width
          ColumnLayout {
            Layout.fillWidth: true
            Layout.preferredWidth: 1
            spacing: Style.space(4)
            Copy { Layout.fillWidth: true; text: root.t(card.sdk.key) + "  ·  " + card.sdk.key.toUpperCase(); font.bold: true }
            Hint {
              Layout.fillWidth: true
              text: card.sdk.installed ? card.sdk.installed + "  ·  " + root.stateText(card.sdk)
                : root.t(card.missing ? "missing" : card.sdk.module === "available" ? "external" : "unknown")
              color: card.update ? root.accent : root.ink
            }
            Hint {
              Layout.fillWidth: true
              visible: card.missing || card.extra
              text: card.missing ? root.t(card.sdk.key + "Hint") :
                    root.t("optional").arg(card.sdk.missing.map(k => root.t("stage." + k, k)).join(", "))
            }
          }
          Action {
            Layout.fillWidth: false
            visible: card.update || card.missing || (card.extra && !card.ahead) || card.repair
            enabled: !doctor.running
            text: root.t(card.update ? "upgrade" : card.missing ? "install" : card.repair ? "fix" : "add")
            onClicked: root.setup(card.sdk.key, card.update ? ["--update", card.sdk.pinned] : card.repair ? ["--repair-module"] : card.extra ? ["--extras"] : [])
          }
        }
        Hint {
          visible: card.newerRecipe
          text: root.t(card.ahead ? "installedAhead" : "recipeAhead").arg(card.sdk.pinned)
        }
        Action {
          visible: card.newerRecipe
          width: parent.width
          text: root.t("recipeGuide")
          onClicked: root.link("https://github.com/rsd/omarchy-nvidia-sdks/blob/main/INSTALL.md")
        }
        Hint {
          visible: card.sdk.module !== "available" && !card.missing
          text: root.t("module").arg(card.sdk.module) + (card.sdk.reason ? " · " + card.sdk.reason : "")
        }
        Action {
          visible: card.extra && card.sdk.missing.includes("mic-focus")
          width: parent.width
          text: root.t("focus")
          onClicked: root.link("https://catalog.ngc.nvidia.com/orgs/nvidia/teams/maxine/models/afx_speaker_focus")
        }
        Hint { visible: !!text; text: (card.sdk.issues || []).join(" · ") }
        Action {
          width: parent.width
          visible: card.missing
          text: root.t("access")
          onClicked: root.sdkLink(card.sdk.key)
        }
      }
    }
    PanelSeparator { foreground: root.ink }
    Hint {
      text: (setupPage.info.cards || []).map(c => [c.name, c.arch, c.driver, c.issue].filter(Boolean).join(" · ")).join("\n") ||
            root.t(doctor.running ? "loading" : "gpu")
    }
    Hint {
      visible: !!setupPage.info.sdks
      text: root.t("devices").arg(setupPage.info.loopback || root.t("loopback")).arg(root.t(setupPage.info.ngc ? "ngc" : "noNgc"))
    }
    Action {
      width: parent.width
      text: root.t(root.advanced ? "less" : "more")
      selected: root.advanced
      onClicked: root.advanced = !root.advanced
    }
    Column {
      width: parent.width
      visible: root.advanced
      spacing: Style.space(8)
      Hint { text: root.t("account") }
      RowLayout {
        width: parent.width
        Action { text: root.t("cli"); onClicked: root.link("https://org.ngc.nvidia.com/setup/installers/cli") }
        Action { text: root.t("key"); onClicked: root.link("https://org.ngc.nvidia.com/setup/personal-keys") }
      }
      Action { width: parent.width; text: root.t("focus"); onClicked: root.link("https://catalog.ngc.nvidia.com/orgs/nvidia/teams/maxine/models/afx_speaker_focus") }
      RowLayout {
        width: parent.width
        Action { text: root.t("repairBase"); onClicked: root.setup("base") }
        Action { text: root.t("guide"); onClicked: root.link("https://github.com/rsd/omarchy-broadcast/blob/main/INSTALL.md") }
      }
      RowLayout {
        width: parent.width
        Action { text: root.t("restart"); enabled: root.canRestart; onClicked: root.restart() }
        Action {
          text: root.t("logs")
          onClicked: root.terminal(["journalctl","--user","-f","-n","80","-u","omarchy-broadcastd","-u","omarchy-broadcast-mic","-u","omarchy-broadcast-audiod"])
        }
      }
    }
  }
}
