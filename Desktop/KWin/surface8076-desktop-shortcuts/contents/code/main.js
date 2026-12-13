function createDesktop() {
    var count = workspace.desktops.length;
    workspace.createDesktop(count, "");
    var desktops = workspace.desktops;
    if (desktops.length > count) {
        workspace.currentDesktop = desktops[desktops.length - 1];
    }
}
function removeCurrentDesktop() {
    var desktops = workspace.desktops;
    if (desktops.length <= 1) return;
    var current = workspace.currentDesktop;
    var index = -1;
    for (var i = 0; i < desktops.length; i++) {
        if (desktops[i].id === current.id) { index = i; break; }
    }
    if (index < 0) return;
    var target = desktops[index > 0 ? index - 1 : 1];
    workspace.currentDesktop = target;
    workspace.removeDesktop(current);
}
registerShortcut("SurfaceCreateVirtualDesktop", "Create virtual desktop and switch to it", "Meta+Ctrl+N", createDesktop);
registerShortcut("SurfaceRemoveVirtualDesktop", "Remove current virtual desktop", "Meta+Ctrl+Delete", removeCurrentDesktop);
print("Surface virtual desktop shortcuts registered");
