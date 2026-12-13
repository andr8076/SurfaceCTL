#!/usr/bin/env python3
"""SurfaceCTL control panel and status interface."""
import argparse
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path
from backend import snapshot
from policy import PowerPolicy, Decision
from configuration import load
from presentation import combined_charge, duration, policy_summary

def live_status():
    path = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "surfacectl-power/status.json"
    try:
        data = json.loads(path.read_text())
        os.kill(data["pid"], 0)
        age = time.clock_gettime(time.CLOCK_BOOTTIME) - data["updated"]
        if not 0 <= age < 45:
            return None
        return data
    except (OSError, ValueError, KeyError, TypeError):
        return None

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="Print hardware and policy as JSON")
    parser.add_argument("--watch", action="store_true", help="Observe policy without executing it")
    args = parser.parse_args()
    settings = load()
    policy = PowerPolicy(settings)
    def current():
        s, batteries = snapshot()
        d = policy.evaluate(s)
        return s, batteries, d
    if args.status or args.watch:
        while True:
            s, batteries, d = current()
            live = live_status()
            print(json.dumps(live if live else dict(preview=True, power=asdict(s), batteries=batteries,
                                  decision=asdict(d)), ensure_ascii=False), flush=True)
            if not args.watch:
                return
            time.sleep(settings["poll_seconds"])
    from PySide6.QtCore import QTimer, Qt, QProcess
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QProgressBar, QPushButton, QTabWidget, QFrame)
    from datetime import datetime
    import extra_maintenance as extra
    from maintenance_client import evaluate as maintenance_evaluate, read_status
    from settings_ui import SettingsPanel
    import gpu_reserve
    import gpu_fault
    import battery_policy
    from battery_explanation import explain_status
    from backend import run
    from ui_layout import status_grid, status_row
    from power_widgets import STYLE, Card, ResponsiveGrid, scroll_page, label
    app = QApplication(sys.argv[:1])
    app.setApplicationName("SurfaceCTL")
    app.setWindowIcon(QIcon.fromTheme("preferences-system", QIcon.fromTheme("battery")))
    window = QWidget()
    window.setObjectName("powerWindow")
    window.setWindowTitle("SurfaceCTL")
    window.resize(980, 760)
    window.setMinimumSize(420, 400)
    app.setStyleSheet(STYLE)
    # Refresh the stylesheet's cached palette when Plasma changes colour scheme.
    theme_pending = False
    def refresh_theme():
        nonlocal theme_pending
        try:
            app.setStyleSheet("")
            app.setStyleSheet(STYLE)
        finally:
            theme_pending = False
    def palette_changed(*_):
        nonlocal theme_pending
        if not theme_pending:
            theme_pending = True
            QTimer.singleShot(0, refresh_theme)
    app.paletteChanged.connect(palette_changed)
    shell = QVBoxLayout(window)
    shell.setContentsMargins(16, 12, 16, 8)
    shell.setSpacing(6)
    header = QHBoxLayout()
    icon = QLabel()
    icon.setPixmap(QIcon.fromTheme("preferences-system", QIcon.fromTheme("battery")).pixmap(32,32))
    if not icon.pixmap().isNull():
        icon.setFixedSize(34,34)
        header.addWidget(icon,0,Qt.AlignTop)
    header_text = QVBoxLayout();header_text.setSpacing(2)
    header_text.addWidget(label("SurfaceCTL","headline"))
    service_label = label("Checking background service…",muted=True)
    header_text.addWidget(service_label)
    profile_value = label("Checking power profile…", muted=True)
    header_text.addWidget(profile_value)
    header.addLayout(header_text,1)
    refresh = QPushButton("Refresh")
    refresh.setIcon(QIcon.fromTheme("view-refresh"))
    header.addWidget(refresh,0,Qt.AlignTop)
    shell.addLayout(header)
    tabs = QTabWidget()
    tabs.setUsesScrollButtons(True)
    shell.addWidget(tabs,1)
    scroll, layout = scroll_page()
    tabs.addTab(scroll, "Overview")
    hero = Card("Battery","battery")
    total_row = QHBoxLayout()
    total = label("—","batteryNumber",wrap=False)
    total_row.addWidget(total,0,Qt.AlignVCenter)
    source_col = QVBoxLayout();source_col.setSpacing(3)
    source_col.addWidget(label("TOTAL CHARGE","eyebrow",muted=True))
    source = label("Checking…","cardTitle")
    source_col.addWidget(source)
    total_row.addLayout(source_col,1)
    hero.body.addLayout(total_row)
    total_bar = QProgressBar();total_bar.setObjectName("combinedBattery")
    total_bar.setRange(0,100);total_bar.setTextVisible(False)
    hero.body.addWidget(total_bar)
    rows = {}
    battery_cards = []
    for key, name, icon_name in (("BAT1","Tablet","computer-tablet"),("BAT2","Keyboard base","computer-laptop")):
        card = QWidget()
        sub = QVBoxLayout(card);sub.setContentsMargins(0,0,0,0);sub.setSpacing(5)
        row = QHBoxLayout()
        row.addWidget(label(name,"cardTitle"),1)
        pct = label("—","batteryPercent",wrap=False)
        row.addWidget(pct)
        sub.addLayout(row)
        bar = QProgressBar();bar.setRange(0,100);bar.setTextVisible(False)
        sub.addWidget(bar)
        details = label("Checking…",muted=True)
        sub.addWidget(details)
        rows[key] = (bar, details, pct)
        battery_cards.append(card)
    hero.body.addWidget(ResponsiveGrid(battery_cards,600))
    layout.addWidget(hero)
    section_title = label("System controls","cardTitle")
    layout.addWidget(section_title)
    def open_settings(key):
        tabs.setCurrentWidget(settings_panel)
        settings_panel.show_section(key)
    def action_button(card, title, key):
        btn = QPushButton(title)
        btn.clicked.connect(lambda:open_settings(key))
        card.body.addStretch()
        card.body.addWidget(btn)
    priority = Card("Battery priority","battery")
    battery_mode_label = label("Checking…","cardTitle")
    priority.body.addWidget(battery_mode_label)
    battery_mode_detail = label(muted=True)
    priority.body.addWidget(battery_mode_detail)
    action_button(priority,"Change priority","battery")
    reserve = Card("NVIDIA reserve","video-display")
    reserve_label = label("Checking…","cardTitle")
    reserve.body.addWidget(reserve_label)
    action_button(reserve,"Configure protection","gpu")
    sleep = Card("Sleep & hibernate","preferences-system-power-management")
    sleep_summary = label("Checking…","cardTitle")
    sleep.body.addWidget(sleep_summary)
    sleep_detail = label(muted=True)
    sleep.body.addWidget(sleep_detail)
    action_button(sleep,"Configure sleep","sleep")
    maintenance = Card("Software updates","system-software-update")
    maintenance_summary = label("Checking…","cardTitle")
    maintenance.body.addWidget(maintenance_summary)
    maintenance_detail = label(muted=True)
    maintenance.body.addWidget(maintenance_detail)
    action_button(maintenance,"Configure updates","maintenance")
    cache_card = Card("Intelligent caching","preferences-system-performance")
    cache_summary = label("Checking…","cardTitle")
    cache_detail = label(muted=True)
    cache_card.body.addWidget(cache_summary)
    cache_card.body.addWidget(cache_detail)
    action_button(cache_card,"Configure caching","cache")
    layout.addWidget(ResponsiveGrid([priority,reserve,sleep,maintenance,cache_card],690))
    layout.addStretch()
    settings_panel = SettingsPanel(settings,lambda values:apply_settings(values))
    tabs.addTab(settings_panel,"Settings")
    details_page, detail_layout = scroll_page()
    tabs.addTab(details_page,"Details")
    status_box = Card("Automatic power policy","preferences-system-power-management")
    form_host = QWidget();form = status_grid(form_host)
    form.setContentsMargins(0,0,0,0)
    status_box.body.addWidget(form_host)
    fields = {}
    for key, name in (("policy","Configured action"), ("lock","Session"), ("display","Display"),
                      ("next","Current activity"), ("timer","Countdown"), ("blockers","Sleep blockers"), ("hibernate","Hibernation")):
        fields[key] = status_row(form, name, "Checking…")
    detail_layout.addWidget(status_box)
    mbox = Card("Maintenance history","system-software-update")
    mform_host = QWidget();mform = status_grid(mform_host);mform.setContentsMargins(0,0,0,0)
    mbox.body.addWidget(mform_host)
    for key, name in (("maintenance","Status"), ("last","Last successful update"), ("result","Last result"), ("due","Next maintenance")):
        fields[key] = status_row(mform, name)
    for kind, name in (("flatpak","Flatpak"),("aur","AUR"),("steam","Steam")):
        fields[kind] = status_row(mform, name)
    review = QPushButton("Open AUR maintenance log…")
    review.setToolTip("View automatic AUR maintenance results and errors in the system journal.")
    review.clicked.connect(lambda:QProcess.startDetached("/usr/bin/konsole",["--hold","-e","/usr/bin/journalctl","-u","surfacectl-aur-maintenance.service","-n","150","--no-pager"]))
    mbox.body.addWidget(review)
    detail_layout.addWidget(mbox)
    cbox = Card("Application caching","preferences-system-performance")
    cform_host = QWidget();cform = status_grid(cform_host);cform.setContentsMargins(0,0,0,0)
    cbox.body.addWidget(cform_host)
    for key,name in (("cache_status","Status"),("cache_last","Last execution"),("cache_bytes","Last requested data"),("cache_learned","Learned application launches")):
        fields[key] = status_row(cform,name)
    detail_layout.addWidget(cbox)
    detail_layout.addStretch()
    def update():
        s, batteries, d = current()
        live = live_status()
        if live:
            try:
                d = Decision(**live["decision"])
                service_label.setText("Background service active")
            except (KeyError, TypeError):
                live = None
        if not live:
            service_label.setText("Background service not reporting · local preview only")
        base_state = gpu_reserve.attachment()
        combined = combined_charge([b for b in batteries if b.get("id") in ("BAT1","BAT2")
                                    and not (base_state == "detached" and b.get("id") == "BAT2")])
        total.setText("—" if combined is None else f"{combined}%")
        total_bar.setValue(combined or 0)
        source.setText({True:"Charger connected",False:"On battery",None:"Power source unknown"}[s.ac])
        by_id = {b["id"]: b for b in batteries}
        stage = gpu_reserve.from_snapshot(settings, s.ac, batteries, base_state)
        reserve_label.setText(gpu_fault.detail() or gpu_reserve.describe(stage, by_id.get("BAT2", {}).get("capacity")))
        selected, explanation = explain_status(settings["battery_mode"], battery_policy.status(),
            s.ac, batteries, battery_policy.INSTALLED.is_file(), live is not None, base_state, settings)
        battery_mode_label.setText(selected)
        battery_mode_detail.setText(explanation)
        settings_panel.battery_live.setText("Applied mode: "+selected+" · "+explanation)
        for key, (bar, detail, pct) in rows.items():
            b = by_id.get(key)
            if key == "BAT2" and base_state == "detached":
                bar.setValue(0); pct.setText("—"); detail.setText("Keyboard detached")
                continue
            if b is None or b["capacity"] is None:
                bar.setValue(0); pct.setText("—"); detail.setText("Reading unavailable")
                continue
            bar.setValue(b["capacity"]); pct.setText(f'{b["capacity"]}%')
            health = (100 * b["energy_full"] / b["energy_full_design"]
                      if b["energy_full"] is not None and b["energy_full_design"] else None)
            energy = b.get("energy_now")
            detail.setText((b["status"] or "Unknown") +
                           (f" · {energy / 1e6:.1f} Wh" if isinstance(energy,(int,float)) else "") +
                           (f" · Health {health:.0f}%" if health is not None else ""))
        fields["policy"].setText(policy_summary(settings, s.ac))
        fields["lock"].setText({True:"Locked",False:"Unlocked",None:"Unknown"}[s.locked])
        fields["display"].setText({True:"Off",False:"On",None:"Unknown"}[s.display_off])
        fields["next"].setText(live["detail"] if live else d.reason)
        fields["timer"].setText(duration(d.remaining))
        reasons = live.get("blockers") if live else None
        fields["blockers"].setText("Unknown" if reasons is None else "\n".join(reasons) if reasons else "None")
        fields["blockers"].setTextFormat(Qt.PlainText)
        fields["hibernate"].setText("Available" if s.can_hibernate else "Unavailable")
        if not settings["maintenance_enabled"]:
            fields["maintenance"].setText("Disabled")
        else:
            mstate, message = maintenance_evaluate(settings["maintenance_interval_hours"])
            fields["maintenance"].setText(message)
        history = read_status()
        stamp = history.get("last_success")
        fields["last"].setText(datetime.fromtimestamp(stamp).strftime("%d %b %Y, %H:%M") if isinstance(stamp,(int,float)) else "Not recorded")
        fields["result"].setText(str(history.get("message") or "No maintenance run recorded"))
        if not settings["maintenance_enabled"]:
            next_run = "Disabled"
        elif not isinstance(stamp,(int,float)):
            next_run = "Next eligible charging cycle"
        else:
            due = stamp + settings["maintenance_interval_hours"] * 3600
            next_run = "Next eligible charging cycle" if due <= time.time() else datetime.fromtimestamp(due).strftime("%d %b %Y, %H:%M")
        fields["due"].setText(next_run)
        extra_status = extra.read_status()
        for kind in ("flatpak","aur","steam"):
            entry=extra_status.get(kind,{})
            if not extra.available(kind):
                msg="Administrator setup required" if kind=="aur" else "Not installed"
            elif not settings["maintenance_enabled"] or not settings["maintenance_"+kind]:
                msg="Disabled"
            else:
                msg=str(entry.get("message") or "Waiting for first maintenance cycle")
            fields[kind].setText(msg)
        review.setEnabled(extra.available("aur") and bool(__import__("shutil").which("konsole")))
        sleep_summary.setText(fields["policy"].text())
        sleep_detail.setText(fields["next"].text())
        maintenance_summary.setText(fields["maintenance"].text())
        maintenance_detail.setText("Next: "+next_run if settings["maintenance_enabled"] else "Updates are not scheduled.")
        from cache_controller import read_status as cache_status
        cs = cache_status()
        message = "Disabled" if not settings["cache_enabled"] else cs.get("message","Waiting for background service")
        cache_summary.setText("Enabled" if settings["cache_enabled"] else "Disabled")
        cache_detail.setText(message)
        fields["cache_status"].setText(message)
        stamp = cs.get("last_run")
        fields["cache_last"].setText(datetime.fromtimestamp(stamp).strftime("%d %b %Y, %H:%M") if isinstance(stamp,(int,float)) else "Not recorded")
        fields["cache_bytes"].setText(f'{cs.get("advised_bytes",0)/1048576:.1f} MiB' if stamp else "—")
        fields["cache_learned"].setText(str(cs.get("launches",0)))
        profile = run("/usr/bin/powerprofilesctl","get")
        profile_text = "System power profile: "+{"power-saver":"Power saver","balanced":"Balanced","performance":"Performance"}.get(profile,"Unavailable")
        guard = (live or {}).get("charging_profile") or {}
        if guard.get("message"):
            profile_text += " · " + guard["message"]
        profile_value.setText(profile_text)

    timer = QTimer(window)
    timer.timeout.connect(update)
    timer.start(settings["poll_seconds"] * 1000)
    def apply_settings(values):
        nonlocal settings
        settings = values; policy.settings = values
        timer.setInterval(settings["poll_seconds"] * 1000)
        update()
    refresh.clicked.connect(update)
    update()
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
