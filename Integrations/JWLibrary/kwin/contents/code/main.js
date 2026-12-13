const appId = "waydroid.org.jw.jwlibrary.mobile";
const windows = new Set();
function unit(method) {
    callDBus("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", method, "jw-library-stop.timer", "replace");
}
function added(w) {
    if (!w.normalWindow || (String(w.resourceClass) !== appId && String(w.desktopFileName) !== appId) || windows.has(w)) return;
    windows.add(w);
    unit("StopUnit");
    callDBus("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "StartUnit", "jw-library-immersive.timer", "replace");
    print("JW lifecycle: window added");
}
workspace.windowAdded.connect(added);
workspace.windowRemoved.connect(function(w) {
    if (!windows.delete(w) || windows.size !== 0) return;
    print("JW lifecycle: last window closed; scheduling Android stop");
    unit("StartUnit");
});
for (const w of workspace.windowList()) added(w);
