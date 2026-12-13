var touchEdges = [];
var mouseEdges = [];
function activate() {
    callDBus("org.kde.kglobalaccel", "/component/plasmashell",
        "org.kde.kglobalaccel.Component", "invokeShortcut", "activate widget 29");
}
function edges(key, allowed) {
    var raw = readConfig(key, "");
    return String(raw).split(",").map(function(v) {
        return v.trim() === "" ? -1 : Number(v);
    }).filter(function(v, i, a) {
        return allowed.indexOf(v) !== -1 && a.indexOf(v) === i;
    });
}
function refresh() {
    touchEdges.forEach(function(e) { unregisterTouchScreenEdge(e); });
    mouseEdges.forEach(function(e) { unregisterScreenEdge(e); });
    touchEdges = edges("TouchBorderActivate", [0, 2, 4, 6]);
    mouseEdges = edges("BorderActivate", [0, 1, 2, 3, 4, 5, 6, 7]);
    touchEdges.forEach(function(e) { registerTouchScreenEdge(e, activate); });
    mouseEdges.forEach(function(e) { registerScreenEdge(e, activate); });
    print("Surface Quick Access: touch edges " + touchEdges.join(",") + "; mouse edges " + mouseEdges.join(","));
}
options.configChanged.connect(refresh);
refresh();
