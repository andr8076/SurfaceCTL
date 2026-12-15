import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PC
import org.kde.plasma.plasma5support as P5
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid
import org.kde.taskmanager as TM

PlasmoidItem {
    id: root
    property var info: ({blocked: false, available: false, helper: false, state: "Checking…", recoveryDetail: "", rtd3Review: "", byPid: {}, processes: {}, overrideCount: 0})
    property bool details: false
    property string query: ""
    property string gpuFilter: "All"
    property bool resetConfirm: false
    property bool errorMessage: false
    readonly property color intelColor: Kirigami.Theme.highlightColor
    readonly property color nvidiaColor: Kirigami.Theme.positiveTextColor
    readonly property color inactiveColor: Kirigami.Theme.disabledTextColor
    readonly property color statusColor: info.blocked || info.state === "Restart required" || !!info.rtd3Review ? "#e6b422" : !info.available ? inactiveColor : info.state === "D0" ? nvidiaColor : intelColor
    readonly property string friendlyState: info.blocked ? "Blocked" : !info.available ? info.state : info.state === "D3cold" ? "Powered off" : info.state === "D0" ? "Awake" : info.state === "D3hot" ? "Standby" : info.state
    function tint(c, a) { return Qt.rgba(c.r,c.g,c.b,a) }
    function processCount(g) { let a=info.processes[g] || []; return a.reduce((n,x)=>n+x.pids.length,0) }
    function sameApp(a,b) { return a && b && (a.appId && b.appId ? a.appId===b.appId : a.pid===b.pid) }
    function isFirst(row) {
        if (!taskRepeater) return true
        for (let i=0;i<row.index;i++) {let other=taskRepeater.itemAt(i);if (other && other.windowTask && sameApp(row,other)) return false}
        return true
    }
    function groupGpu(row) {
        let values=[]
        if (taskRepeater) for (let i=0;i<taskRepeater.count;i++) {
            let item=taskRepeater.itemAt(i)
            if (item && item.windowTask && sameApp(row,item)) {
                let a=info.byPid[String(item.pid)] || []; for(let g of a) if(values.indexOf(g)===-1) values.push(g)
            }
        }
        if (!values.length) values=info.byPid[String(row.pid)] || []
        return values.length ? values.join(" + ") : "Not detected"
    }
    function matches(row) {
        return row.windowTask && row.pid>1 && isFirst(row) && (!query || row.appName.toLowerCase().includes(query.toLowerCase())) && (gpuFilter==="All" || row.gpuLabel.includes(gpuFilter))
    }
    function showResult(v) { errorMessage=!!v.error;message=v.error || v.message || "Done" }
    function quickRefresh() {run(["quick"],function(v){if(!v.error)info=Object.assign({},info,v)})}
    function resetSteam() {resetConfirm=false;busy=true;run(["reset-steam"],function(v){busy=false;showResult(v);refresh()})}
    property string message: ""
    property bool busy: false
    property string pendingGpu: ""
    property string pendingApp: ""
    property string pendingUrl: ""
    property string pendingStorage: ""
    property string pendingName: ""
    property int pendingPid: 0
    property var pendingPids: []
    property string token: ""
    property var callbacks: ({})
    property var taskRepeater: null
    readonly property string program: "/bin/sh"
    // Select a contrasting outline from the live Plasma palette, not the
    // global colour scheme name (the panel can use a different palette).
    readonly property color gpuIconForeground: Kirigami.Theme.textColor
    readonly property bool gpuIconDark: (0.2126 * gpuIconForeground.r + 0.7152 * gpuIconForeground.g + 0.0722 * gpuIconForeground.b) > 0.5
    readonly property string gpuIconState: info.blocked || info.state === "Restart required" || !!info.rtd3Review ? "blocked-yellow" : !info.available ? "detached" : info.state === "D0" ? "awake" : "sleep"
    readonly property string gpuIconName: "surface-gpu-" + gpuIconState + (gpuIconDark ? "-dark" : "")
    Plasmoid.icon: gpuIconName
    Plasmoid.title: "GPU Control"
    Plasmoid.status: PlasmaCore.Types.ActiveStatus
    toolTipMainText: "GPU Control"
    toolTipSubText: "RTX 3000 · " + friendlyState + (info.rtd3Review ? " · Power policy needs review" : "")
    function quote(s) { return "'" + String(s).replace(/'/g,"'\\''") + "'" }
    function run(args, cb) {
        let cmd = quote(program) + " -c " + quote('exec /usr/bin/surface-gpu-control "$@"') + " surfacectl " + args.map(quote).join(" ")
        if (callbacks[cmd]) return
        callbacks[cmd] = cb
        exec.connectSource(cmd)
    }
    function refresh() { run(["status"], function(v) { if (!v.error) info = v; else message = v.error }) }
    function policy() {
        busy = true; message = ""; errorMessage=false;
        run(["policy", info.blocked ? "unblock" : "block"], function(v) {
            busy = false; showResult(v); refresh()
        })
    }
    function gpuFor(pid) { let a = info.byPid[String(pid)]; return a && a.length ? a.join(" + ") : "Not detected" }
    function choose(gpu, app, url, storage, name, pid) {
        pendingGpu = gpu; pendingApp = app; pendingUrl = url; pendingStorage = storage; pendingName = name; pendingPid = pid; message = ""; errorMessage=false
    }
    function cancel() { pendingGpu = ""; pendingApp = ""; token = ""; }
    function confirmRestart() {
        let group = []
        if (!taskRepeater) { message = "Application list is unavailable."; cancel(); return }
        for (let i=0; i<taskRepeater.count; i++) {
            let item=taskRepeater.itemAt(i)
            if (item && item.windowTask && item.pid>1 && ((pendingApp && item.appId===pendingApp) || item.pid===pendingPid)) group.push(item.pid)
        }
        if (!group.length) { message = "The application is no longer open."; cancel(); return }
        pendingPids = group
        busy = true
        run(["prepare", pendingGpu, group.join(","), pendingApp, pendingUrl, pendingStorage], function(v) {
            if (v.error) { showResult(v); busy=false; cancel(); return }
            token=v.token
            // Walk backwards so removing a row cannot shift the next lower row.
            if (!taskRepeater) { message="Application list closed; no restart performed."; busy=false; cancel(); return }
            for (let i=taskRepeater.count-1; i>=0; i--) {
                let item=taskRepeater.itemAt(i)
                if (item && item.windowTask && pendingPids.indexOf(item.pid)!==-1) tasks.requestClose(tasks.makeModelIndex(i))
            }
            message="Waiting for the application to close normally…"
            let t=token; cancel()
            run(["launch",t],function(v2){busy=false;showResult(v2);refresh()})
        })
    }
    P5.DataSource {
        id: exec
        engine: "executable"
        onNewData: function(sourceName,data) {
            disconnectSource(sourceName)
            let cb=root.callbacks[sourceName]; delete root.callbacks[sourceName]
            if (!cb) return
            try { cb(JSON.parse(data.stdout)) }
            catch (e) { cb({error: String(data.stderr || "GPU control returned no result")}) }
        }
    }
    TM.TasksModel { id: tasks; groupMode: TM.TasksModel.GroupDisabled; filterByVirtualDesktop: false; filterByActivity: false }
    Timer { interval: 2500; repeat: true; running: root.expanded; onTriggered: root.refresh() }
    onExpandedChanged: { if (root.expanded) refresh(); else if (!busy) {cancel(); resetConfirm=false} }
    Component.onCompleted: quickRefresh()
    Timer { interval: 8000; repeat: true; running: !root.expanded; onTriggered: root.quickRefresh() }
    component GpuCard: Rectangle {
        property string gpuName
        property string modelName
        property string stateText
        property string countText
        property color accent
        Layout.fillWidth: true
        Layout.preferredHeight: Kirigami.Units.gridUnit * 4.65
        radius: Kirigami.Units.largeSpacing
        color: root.tint(accent,0.07)
        border.color: root.tint(accent,0.26)
        border.width: 1
        ColumnLayout {
            anchors.fill: parent; anchors.margins: Kirigami.Units.largeSpacing; spacing: 2
            RowLayout {
                Layout.fillWidth: true
                PC.Label { text: gpuName; font.bold: true; Layout.fillWidth: true }
                Rectangle { implicitWidth: 9; implicitHeight: 9; radius: width/2; color: accent }
            }
            PC.Label { text: modelName; opacity: 0.7; font.pointSize: Kirigami.Theme.smallFont.pointSize; Layout.fillWidth: true; elide: Text.ElideRight }
            Item { Layout.fillHeight: true }
            PC.Label { text: stateText; color: accent; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
            PC.Label { text: countText; opacity: 0.8; font.pointSize: Kirigami.Theme.smallFont.pointSize }
        }
    }
    fullRepresentation: Item {
        Layout.minimumWidth: Kirigami.Units.gridUnit * 24
        Layout.minimumHeight: Kirigami.Units.gridUnit * 25
        Layout.preferredWidth: Kirigami.Units.gridUnit * 27
        Layout.preferredHeight: Kirigami.Units.gridUnit * 32
        ColumnLayout {
            anchors.fill: parent; anchors.margins: Kirigami.Units.largeSpacing; spacing: Kirigami.Units.smallSpacing
            RowLayout {
                Layout.fillWidth: true
                Kirigami.Icon { source: root.gpuIconName; implicitWidth: Kirigami.Units.iconSizes.large; implicitHeight: width }
                ColumnLayout {
                    Layout.fillWidth: true; spacing: 0
                    PC.Label { text: "GPU Control"; font.bold: true; font.pointSize: Kirigami.Theme.defaultFont.pointSize * 1.3 }
                    PC.Label { text: "Surface Book  ·  Hybrid graphics"; opacity: 0.7; font.pointSize: Kirigami.Theme.smallFont.pointSize }
                }
                PC.Button { icon.name: "view-refresh"; Accessible.name: "Refresh GPU status"; onClicked: root.refresh() }
            }
            RowLayout {
                Layout.fillWidth: true; spacing: Kirigami.Units.smallSpacing
                GpuCard { gpuName: "Intel"; modelName: "Iris Plus Graphics"; stateText: "Integrated"; countText: root.processCount("Intel") + " device clients"; accent: root.intelColor }
                GpuCard { gpuName: "NVIDIA"; modelName: "Quadro RTX 3000"; stateText: root.friendlyState; countText: root.processCount("NVIDIA") + " device clients"; accent: root.statusColor }
            }
            Rectangle {
                Layout.fillWidth: true; Layout.preferredHeight: policyRow.implicitHeight + Kirigami.Units.largeSpacing * 2
                radius: Kirigami.Units.largeSpacing; color: root.tint(Kirigami.Theme.textColor,0.045)
                RowLayout {
                    id: policyRow; anchors.fill: parent; anchors.margins: Kirigami.Units.largeSpacing
                    Kirigami.Icon { source: root.info.blocked ? "security-high" : "battery-profile-powersave"; implicitWidth: Kirigami.Units.iconSizes.medium; implicitHeight: width }
                    ColumnLayout {
                        Layout.fillWidth: true; spacing: 2
                        PC.Label { text: root.info.blocked ? "Intel only" : "Automatic graphics"; font.bold: true; Layout.fillWidth: true }
                        PC.Label { text: !root.info.helper ? "Access helper required" : root.info.blocked ? "New NVIDIA access is blocked" : !root.info.available ? root.friendlyState : "NVIDIA available when needed"; opacity: 0.72; font.pointSize: Kirigami.Theme.smallFont.pointSize; Layout.fillWidth: true; elide: Text.ElideRight }
                    }
                    PC.Button { text: root.info.blocked ? "Allow NVIDIA" : "Block NVIDIA"; icon.name: root.info.blocked ? "unlock" : "lock"; enabled: !root.busy && !!root.info.helper && root.info.state !== "Restart required"; onClicked: root.policy(); Layout.minimumHeight: Kirigami.Units.gridUnit * 2.1 }
                }
            }
            PC.Label {
                visible: !!root.info.rtd3Review
                Layout.fillWidth: true
                text: root.info.rtd3Review || ""
                wrapMode: Text.WordWrap
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                color: root.statusColor
            }
            PC.Label {
                visible: !root.info.available && !!root.info.recoveryDetail && root.friendlyState !== "Detached"
                Layout.fillWidth: true
                text: root.info.recoveryDetail || ""
                wrapMode: Text.WordWrap
                font.pointSize: Kirigami.Theme.smallFont.pointSize
                color: root.statusColor
            }
            RowLayout {
                Layout.fillWidth: true
                PC.Button { text: "Applications"; checkable: true; checked: !root.details; onClicked: {root.details=false; checked=Qt.binding(()=>!root.details)}
                    Layout.fillWidth: true; Layout.minimumHeight: Kirigami.Units.gridUnit*2 }
                PC.Button { text: "Process details"; checkable: true; checked: root.details; onClicked: {root.details=true; checked=Qt.binding(()=>root.details)}
                    Layout.fillWidth: true; Layout.minimumHeight: Kirigami.Units.gridUnit*2 }
            }
            RowLayout {
                visible: !root.details; Layout.fillWidth: true
                PC.TextField { id: search; placeholderText: "Find application…"; text: root.query; onTextChanged: root.query=text; Layout.fillWidth: true; Layout.minimumWidth: 0; Layout.minimumHeight: Kirigami.Units.gridUnit * 2 }
                PC.Button { visible: !!root.query; icon.name: "edit-clear"; Accessible.name: "Clear search"; onClicked: {search.clear();root.query=""} }
                PC.ComboBox { implicitWidth: Kirigami.Units.gridUnit * 8; implicitHeight: Kirigami.Units.gridUnit * 2; Layout.preferredWidth: implicitWidth; Layout.preferredHeight: implicitHeight; model: ["All", "Intel", "NVIDIA", "Not detected"]; currentIndex: model.indexOf(root.gpuFilter); onActivated: root.gpuFilter=currentText; Layout.minimumHeight: Kirigami.Units.gridUnit * 2 }
            }
            Item {
                Layout.fillWidth: true; Layout.fillHeight: true; Layout.minimumHeight: Kirigami.Units.gridUnit * 4; clip: true
                PC.ScrollView {
                    id: applicationScroll
                    anchors.fill: parent; visible: !root.details; clip: true
                    contentWidth: availableWidth
                    contentHeight: applicationList.implicitHeight
                    ColumnLayout {
                        id: applicationList
                        width: applicationScroll.availableWidth
                        height: implicitHeight
                        spacing: Kirigami.Units.smallSpacing
                        Repeater {
                            id: taskRows
                            Component.onCompleted: root.taskRepeater=taskRows
                            Component.onDestruction: if(root.taskRepeater===taskRows) root.taskRepeater=null
                            model: tasks
                            delegate: Rectangle {
                                id: taskRow
                                required property int index
                                required property var model
                                property bool windowTask: !!model.IsWindow
                                property int pid: Number(model.AppPid || 0)
                                property string appId: String(model.AppId || "")
                                property string appName: String(model.AppName || model.display || "Application")
                                property string launcher: String(model.LauncherUrlWithoutIcon || "")
                                property string storage: String(model.StorageId || "")
                                property string gpuLabel: root.groupGpu(taskRow)
                                visible: root.matches(taskRow)
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                clip: true
                                Layout.preferredHeight: appRow.implicitHeight + Kirigami.Units.largeSpacing * 1.4
                                radius: Kirigami.Units.largeSpacing
                                color: root.pendingPid===pid && root.pendingGpu ? root.tint(root.intelColor,0.13) : root.tint(Kirigami.Theme.textColor,0.04)
                                GridLayout {
                                    id: appRow
                                    anchors.fill: parent
                                    anchors.margins: Kirigami.Units.largeSpacing * 0.7
                                    columns: width >= Kirigami.Units.gridUnit * 20 ? 2 : 1
                                    columnSpacing: Kirigami.Units.smallSpacing
                                    rowSpacing: Kirigami.Units.smallSpacing
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                        spacing: Kirigami.Units.smallSpacing
                                        Kirigami.Icon {
                                            source: taskRow.model.decoration
                                            Layout.preferredWidth: Kirigami.Units.iconSizes.medium
                                            Layout.preferredHeight: Kirigami.Units.iconSizes.medium
                                            Layout.alignment: Qt.AlignVCenter
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            spacing: 2
                                            PC.Label {
                                                text: taskRow.appName
                                                elide: Text.ElideRight
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                font.bold: true
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true
                                                Layout.minimumWidth: 0
                                                spacing: 5
                                                Rectangle { implicitWidth: 7; implicitHeight: 7; radius: width/2; color: taskRow.gpuLabel.includes("NVIDIA") ? root.nvidiaColor : taskRow.gpuLabel.includes("Intel") ? root.intelColor : root.inactiveColor }
                                                PC.Label { text: taskRow.gpuLabel; opacity: 0.85; font.pointSize: Kirigami.Theme.smallFont.pointSize; Layout.fillWidth: true; Layout.minimumWidth: 0; elide: Text.ElideRight }
                                            }
                                        }
                                    }
                                    RowLayout {
                                        Layout.fillWidth: appRow.columns === 1
                                        Layout.alignment: Qt.AlignVCenter
                                        spacing: Kirigami.Units.smallSpacing
                                        PC.Button {
                                            text: "Intel"
                                            Layout.fillWidth: true
                                            Layout.preferredWidth: Math.max(implicitWidth, Kirigami.Units.gridUnit * 4.3)
                                            Layout.minimumHeight: Kirigami.Units.gridUnit * 2
                                            enabled: !root.busy && !root.pendingGpu && taskRow.gpuLabel!=="Intel"
                                            onClicked: root.choose("Intel",taskRow.appId,taskRow.launcher,taskRow.storage,taskRow.appName,taskRow.pid)
                                        }
                                        PC.Button {
                                            text: "NVIDIA"
                                            Layout.fillWidth: true
                                            Layout.preferredWidth: Math.max(implicitWidth, Kirigami.Units.gridUnit * 4.3)
                                            Layout.minimumHeight: Kirigami.Units.gridUnit * 2
                                            enabled: !root.busy && !root.pendingGpu && root.info.available && !root.info.blocked && taskRow.gpuLabel!=="NVIDIA"
                                            onClicked: root.choose("NVIDIA",taskRow.appId,taskRow.launcher,taskRow.storage,taskRow.appName,taskRow.pid)
                                        }
                                    }
                                }
                            }
                        }
                        PC.Label { visible: {for(let i=0;i<taskRows.count;i++){let x=taskRows.itemAt(i);if(x && x.visible)return false}return true}
                            text: "No matching applications"; opacity: 0.7; Layout.alignment: Qt.AlignHCenter; Layout.topMargin: Kirigami.Units.largeSpacing*2 }
                    }
                }
                PC.ScrollView {
                    id: detailsScroll
                    anchors.fill: parent; visible: root.details; clip: true
                    contentWidth: availableWidth
                    contentHeight: detailsList.implicitHeight
                    ColumnLayout {
                        id: detailsList
                        width: detailsScroll.availableWidth
                        height: implicitHeight
                        spacing: Kirigami.Units.largeSpacing
                        Repeater {
                            model: ["NVIDIA", "Intel"]
                            delegate: ColumnLayout {
                                required property string modelData
                                Layout.fillWidth: true
                                RowLayout {
                                    Rectangle { implicitWidth: 9; implicitHeight: 9; radius: width/2; color: modelData==="NVIDIA" ? root.nvidiaColor : root.intelColor }
                                    PC.Label { text: modelData + " device clients (" + root.processCount(modelData) + ")"; font.bold: true }
                                }
                                Repeater {
                                    model: root.info.processes[modelData] || []
                                    delegate: RowLayout {
                                        required property var modelData
                                        Layout.fillWidth: true
                                        PC.Label { text: modelData.name; elide: Text.ElideRight; Layout.fillWidth: true }
                                        PC.Label { text: modelData.pids.join(", "); opacity: 0.65; font.pointSize: Kirigami.Theme.smallFont.pointSize; Layout.maximumWidth: Kirigami.Units.gridUnit*10; elide: Text.ElideRight }
                                    }
                                }
                                PC.Label { visible: root.processCount(modelData)===0; text: "No detected device clients"; opacity: 0.7 }
                            }
                        }
                        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.tint(Kirigami.Theme.textColor,0.15) }
                        PC.Label { text: "Steam game preferences"; font.bold: true }
                        PC.Label { text: (root.info.overrideCount || 0) + " saved GPU preference(s). Resetting affects future launches, not running games."; wrapMode: Text.Wrap; Layout.fillWidth: true; opacity: 0.75 }
                        PC.Button { text: root.resetConfirm ? "Confirm reset to automatic" : "Reset Steam preferences"; icon.name: "edit-undo"; enabled: !root.busy && (root.info.overrideCount || 0)>0; onClicked: {if(root.resetConfirm)root.resetSteam();else root.resetConfirm=true}
                    Layout.fillWidth: true; Layout.minimumHeight: Kirigami.Units.gridUnit*2 }
                        PC.Button { visible: root.resetConfirm; text: "Cancel"; onClicked: root.resetConfirm=false }
                        PC.Label { text: "Device handles indicate GPU access, not real-time rendering load. Applications can use both GPUs, and some render through the compositor."; wrapMode: Text.Wrap; Layout.fillWidth: true; opacity: 0.65; font.pointSize: Kirigami.Theme.smallFont.pointSize }
                    }
                }
            }
            Rectangle {
                visible: !!root.pendingGpu; Layout.fillWidth: true
                Layout.preferredHeight: confirmRow.implicitHeight + Kirigami.Units.largeSpacing*2
                radius: Kirigami.Units.largeSpacing; color: root.tint(root.intelColor,0.1); border.color: root.tint(root.intelColor,0.3)
                ColumnLayout {
                    id: confirmRow; anchors.fill: parent; anchors.margins: Kirigami.Units.largeSpacing
                    PC.Label { text: "Restart " + root.pendingName + " on " + root.pendingGpu + "?"; font.bold: true; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    PC.Label { text: "Save your work. All matching windows will close normally."; opacity: 0.75; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    RowLayout {
                        Layout.alignment: Qt.AlignRight
                        PC.Button { text: "Cancel"; enabled: !root.busy; onClicked: root.cancel(); Layout.minimumHeight: Kirigami.Units.gridUnit*2 }
                        PC.Button { text: "Restart"; icon.name: "view-refresh"; enabled: !root.busy; onClicked: root.confirmRestart(); Layout.minimumHeight: Kirigami.Units.gridUnit*2 }
                    }
                }
            }
            RowLayout {
                visible: root.busy || !!root.message; Layout.fillWidth: true
                PC.BusyIndicator { running: root.busy; visible: running; implicitWidth: Kirigami.Units.iconSizes.smallMedium; implicitHeight: width }
                PC.Label { text: root.message || "Working…"; color: root.errorMessage ? Kirigami.Theme.negativeTextColor : Kirigami.Theme.textColor; Layout.fillWidth: true; wrapMode: Text.Wrap }
                PC.Button { visible: !root.busy && !!root.message; icon.name: "dialog-close"; Accessible.name: "Dismiss message"; onClicked: root.message="" }
            }
            PC.Label { visible: !root.pendingGpu && !root.busy && !root.message && !root.details; text: "Restart required to switch GPUs."; opacity: 0.65; font.pointSize: Kirigami.Theme.smallFont.pointSize; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
    }
}
