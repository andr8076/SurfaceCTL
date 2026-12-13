"""Qt policy controls with explicit administrator approval for system settings."""
from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QFormLayout, QLabel, QCheckBox, QSpinBox, QComboBox, QPushButton, QMessageBox, QScrollArea, QTabWidget, QFrame, QGridLayout)
from configuration import DEFAULTS, ACTIONS, save, validate
from sleep_setup import HELPER, helper_available
from extra_maintenance import available
from ui_layout import WrapLabel
from power_widgets import Card, ModeSelector, TouchSpinBox, scroll_page, label
from battery_policy import INSTALLED
from battery_explanation import MODES, RANGE_NOTE, SCOPE_NOTE
from battery_limits import range_note

class SettingsPanel(QWidget):
    def __init__(self, values, on_saved):
        super().__init__()
        self.values = dict(values)
        self.on_saved = on_saved
        self.controls = {}
        self.admin_process = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 0)
        outer.setSpacing(6)
        self.pages = QTabWidget()
        self.pages.setUsesScrollButtons(True)
        outer.addWidget(self.pages, 1)
        self.page_indices = {}
        self.section_anchors = {}
        def page(key, title):
            scroll, sections = scroll_page()
            self.page_indices[key] = self.pages.addTab(scroll, title)
            return sections
        sections = page("battery", "Battery")
        def group(title, description=None, icon=None):
            box = Card(title, icon, description)
            form = QFormLayout()
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            form.setVerticalSpacing(10)
            form.setHorizontalSpacing(14)
            box.body.addLayout(form)
            sections.addWidget(box)
            return form
        def checkbox(form, key, label):
            w = QCheckBox(label)
            self.controls[key] = w
            form.addRow(w)
        def spin(form, key, label, lo, hi, suffix):
            w = TouchSpinBox()
            w.setRange(lo, hi)
            w.setSuffix(suffix)
            self.controls[key] = w
            form.addRow(label, w)
        def combo(form, key, label):
            w = QComboBox()
            for value, name in ACTIONS.items():
                w.addItem(name, value)
            self.controls[key] = w
            form.addRow(label, w)
        form = group("Battery discharge priority", "Decide which battery to use while the keyboard is attached.", "battery")
        mode = ModeSelector([
            (key, title+"\n"+subtitle, description+" "+use_case)
            for key, (title, subtitle, description, use_case) in MODES.items()
        ])
        self.controls["battery_mode"] = mode
        form.addRow(mode)
        self.battery_note = label()
        form.addRow(self.battery_note)
        self.battery_use_case = label(role="eyebrow")
        form.addRow(self.battery_use_case)
        self.battery_range = label(RANGE_NOTE, muted=True)
        form.addRow(self.battery_range)
        form.addRow(label(SCOPE_NOTE, muted=True))
        self.battery_live = label("Checking current firmware state…", muted=True)
        form.addRow(self.battery_live)
        self.battery_advanced_button = QPushButton("Advanced battery settings ▾")
        self.battery_advanced_button.setCheckable(True)
        self.battery_advanced_button.setChecked(False)
        form.addRow(self.battery_advanced_button)
        self.battery_advanced = QWidget()
        advanced = QFormLayout(self.battery_advanced)
        advanced.setContentsMargins(0,4,0,4)
        advanced.setRowWrapPolicy(QFormLayout.WrapLongRows)
        advanced.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        advanced.setVerticalSpacing(10)
        spin(advanced,"battery_balance_min_percent","Minimum charge for balancing",0,100,"%")
        self.controls["battery_balance_min_percent"].field.setSpecialValueText("No limit")
        self.controls["battery_balance_min_percent"].setToolTip("Minimum charge for both batteries. No limit removes your custom cutoff; battery protection remains active.")
        spin(advanced,"battery_balance_hysteresis_percent","Restart margin",0,20," pp")
        self.controls["battery_balance_hysteresis_percent"].setToolTip("Extra charge required before balancing starts again.")
        spin(advanced,"battery_tablet_reserve_percent","Minimum tablet reserve",0,100,"%")
        self.controls["battery_tablet_reserve_percent"].field.setSpecialValueText("Off")
        advanced.addRow(label("Tablet reserve returns battery control to the system when the tablet reaches your chosen minimum.",muted=True))
        self.battery_advanced.setVisible(False)
        self.battery_advanced_button.toggled.connect(self.battery_advanced.setVisible)
        self.battery_advanced_button.toggled.connect(lambda expanded: self.battery_advanced_button.setText("Advanced battery settings ▴" if expanded else "Advanced battery settings ▾"))
        form.addRow(self.battery_advanced)
        form = group("Charging performance", "Prioritize recharging before allowing the normal plugged-in power profile.", "ac-adapter")
        checkbox(form, "charge_profile_enabled", "Use Power Saver below the charging threshold")
        spin(form, "charge_profile_percent", "Allow normal AC profile from", 1, 100, "%")
        form.addRow(label("Uses the combined charge of attached batteries. At the threshold, the normal KDE AC profile resumes. This does not change battery charging limits.", muted=True))
        form = group("NVIDIA protection", "Keep a reserve in the keyboard battery for the dedicated GPU.", "video-display")
        self.section_anchors["gpu"] = sections.itemAt(sections.count()-1).widget()
        checkbox(form, "gpu_reserve_enabled", "Protect NVIDIA from low keyboard battery")
        spin(form, "gpu_warn_percent", "Low battery warning", 1, 100, "%")
        spin(form, "gpu_urgent_percent", "GPU power warning", 1, 99, "%")
        spin(form, "gpu_block_percent", "Restrict new NVIDIA launches", 1, 98, "%")
        spin(form, "gpu_critical_percent", "Critical warning", 1, 97, "%")
        form.addRow(label("Steam and GPU Control respect these reserves. Running apps are never forcibly stopped.", muted=True))
        sections.addStretch()
        sections = page("sleep", "Sleep")
        form = group("Inactivity", "Choose when SurfaceCTL starts counting idle time.", "preferences-system-power-management")
        checkbox(form, "enabled", "Enable automatic power policy")
        checkbox(form, "count_screen_off", "Count time with all displays off")
        form = group("On battery", icon="battery")
        spin(form, "battery_delay_minutes", "Inactive for", 1, 1440, " min")
        combo(form, "battery_action", "Then")
        form = group("Connected to charger", icon="ac-adapter")
        spin(form, "ac_delay_minutes", "Inactive for", 1, 1440, " min")
        combo(form, "ac_action", "Then")
        form = group("While sleeping", icon="system-suspend")
        spin(form, "unplug_delay_minutes", "Hibernate delay after unplugging", 1, 1440, " min")
        self.sleep_note = label(muted=True)
        form.addRow(self.sleep_note)
        sections.addStretch()
        sections = page("maintenance", "Updates")
        form = group("Automatic maintenance", "Check and update software before scheduled sleep on external power.", "system-software-update")
        checkbox(form, "maintenance_enabled", "Run maintenance before sleep")
        spin(form, "maintenance_interval_hours", "Minimum time between updates", 1, 168, " h")
        form = group("Software sources")
        checkbox(form, "maintenance_flatpak", "Update Flatpak apps and runtimes")
        checkbox(form, "maintenance_aur", "Install AUR updates automatically")
        form.addRow(label("AUR packages are built under an isolated, unprivileged account and installed automatically. Community build instructions are trusted; failures are reported in Details.", muted=True))
        checkbox(form, "maintenance_steam", "Update Steam games after maintenance")
        sections.addStretch()
        sections = page("cache", "Performance")
        form = group("Intelligent application caching", "Prepare frequently used application files in reclaimable RAM. No memory is permanently reserved.", "preferences-system-performance")
        checkbox(form, "cache_enabled", "Enable automatic caching")
        checkbox(form, "cache_learning", "Learn application launches and dependencies")
        spin(form, "cache_budget_mib", "Maximum data per run", 128, 512, " MiB")
        spin(form, "cache_min_ram_gib", "Minimum available memory", 8, 24, " GiB")
        form.addRow(label("Runs only on AC power in Performance mode after 60 seconds locked, at most once every 30 minutes. Skips busy systems and running applications.", muted=True))
        form = group("Priority applications", "Choose which application resources may be prepared.", "applications-other")
        checkbox(form, "cache_jw", "JW Library")
        checkbox(form, "cache_chrome", "Google Chrome")
        checkbox(form, "cache_vscode", "Visual Studio Code")
        form.addRow(label("Learning records application IDs and installed resource paths, not documents, browsing history or publications.", muted=True))
        sections.addStretch()
        sections = page("advanced", "Advanced")
        form = group("Status refresh", "Adjust how frequently the background policy checks system status.")
        spin(form, "poll_seconds", "Status refresh interval", 2, 15, " sec")
        sections.addStretch()
        footer = QFrame();footer.setObjectName("settingsFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(0, 10, 0, 5)
        self.message = label("Changes take effect when you select Apply.", muted=True)
        footer_layout.addWidget(self.message)
        row = QGridLayout();row.setHorizontalSpacing(8)
        defaults = QPushButton("Defaults")
        defaults.setToolTip("Restore default settings without applying them yet.")
        revert = QPushButton("Revert")
        revert.setToolTip("Discard unapplied changes.")
        apply = QPushButton("Apply")
        apply.setProperty("primary", True)
        row.addWidget(defaults, 0, 0)
        row.setColumnStretch(1,1)
        row.addWidget(revert, 0, 2)
        row.addWidget(apply, 0, 3)
        footer_layout.addLayout(row)
        outer.addWidget(footer)
        defaults.clicked.connect(lambda: self.populate(DEFAULTS))
        revert.clicked.connect(lambda: self.populate(self.values))
        apply.clicked.connect(self.apply)
        self.populate(self.values)
        self.controls["battery_action"].currentIndexChanged.connect(self.refresh_controls)
        self.controls["ac_action"].currentIndexChanged.connect(self.refresh_controls)
        self.controls["enabled"].toggled.connect(self.refresh_controls)
        self.controls["cache_enabled"].toggled.connect(self.refresh_controls)
        self.controls["maintenance_enabled"].toggled.connect(self.refresh_controls)
        self.controls["unplug_delay_minutes"].valueChanged.connect(self.refresh_controls)
        self.controls["gpu_reserve_enabled"].toggled.connect(self.refresh_controls)
        self.controls["charge_profile_enabled"].toggled.connect(self.refresh_controls)
        self.controls["battery_mode"].currentIndexChanged.connect(self.refresh_controls)
        for key in ("battery_balance_min_percent","battery_balance_hysteresis_percent","battery_tablet_reserve_percent"):
            self.controls[key].valueChanged.connect(self.refresh_controls)
        self.refresh_controls()

    def show_section(self, key):
        self.pages.setCurrentIndex(self.page_indices["battery" if key=="gpu" else key])
        scroll = self.pages.currentWidget()
        if key in self.section_anchors:
            anchor=self.section_anchors[key]
            QTimer.singleShot(0,lambda:scroll.ensureWidgetVisible(anchor,0,10))
        else:
            scroll.verticalScrollBar().setValue(0)

    def populate(self, values):
        for key, w in self.controls.items():
            value = values[key]
            if isinstance(w, QCheckBox):
                w.setChecked(value)
            elif isinstance(w, (QComboBox, ModeSelector)):
                w.setCurrentIndex(w.findData(value))
            else:
                w.setValue(value)
        self.refresh_controls()

    def refresh_controls(self):
        c = self.controls
        enabled = c["enabled"].isChecked()
        for key in ("cache_learning", "cache_budget_mib", "cache_min_ram_gib", "cache_jw", "cache_chrome", "cache_vscode"):
            c[key].setEnabled(c["cache_enabled"].isChecked())
        c["count_screen_off"].setEnabled(enabled)
        c["charge_profile_percent"].setEnabled(c["charge_profile_enabled"].isChecked())
        c["battery_mode"].setEnabled(INSTALLED.is_file())
        mode = c["battery_mode"].currentData()
        title, subtitle, description, use_case = MODES.get(mode, MODES["default"])
        self.battery_note.setText(description)
        self.battery_use_case.setText(use_case)
        active=INSTALLED.is_file() and mode in ("balanced","automatic")
        self.battery_range.setVisible(mode in ("balanced", "automatic"))
        keys=("battery_balance_min_percent","battery_balance_hysteresis_percent","battery_tablet_reserve_percent")
        self.battery_range.setText(range_note({k:c[k].value() for k in keys}))
        for key in keys:c[key].setEnabled(active)
        if not INSTALLED.is_file():
            self.battery_live.setText("Administrator setup required. Default behaviour remains unchanged.")
        for key in ("gpu_warn_percent", "gpu_urgent_percent", "gpu_block_percent", "gpu_critical_percent"):
            c[key].setEnabled(c["gpu_reserve_enabled"].isChecked())
        for source in ("battery", "ac"):
            c[source + "_action"].setEnabled(enabled)
            c[source + "_delay_minutes"].setEnabled(enabled and c[source + "_action"].currentData() != "none")
        c["maintenance_enabled"].setEnabled(enabled and c["ac_action"].currentData() != "none")
        c["maintenance_interval_hours"].setEnabled(enabled and c["ac_action"].currentData() != "none" and c["maintenance_enabled"].isChecked())
        for kind in ("aur","flatpak","steam"):
            w=c["maintenance_"+kind]
            w.setEnabled(enabled and c["maintenance_enabled"].isEnabled() and c["maintenance_enabled"].isChecked() and available(kind))
            w.setToolTip("" if available(kind) else {"aur":"Automatic AUR helper","flatpak":"Flatpak","steam":"Steam"}[kind]+" is not installed")
        c["unplug_delay_minutes"].setEnabled(enabled and any(c[x+"_action"].currentData() == "suspend_then_hibernate" for x in ("ac","battery")))
        from daemon import sleep_config_matches
        if sleep_config_matches(c["unplug_delay_minutes"].value()):
            self.sleep_note.setText("System configuration matches this timer.")
        else:
            self.sleep_note.setText("Apply will request administrator approval to install this timer." if helper_available() else "One-time administrator helper installation required to change this timer.")

    def apply(self):
        data = {}
        for key, w in self.controls.items():
            data[key] = w.isChecked() if isinstance(w, QCheckBox) else w.currentData() if isinstance(w, (QComboBox, ModeSelector)) else w.value()
        try:
            data = validate(data)
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid settings", str(exc))
            return
        from daemon import sleep_config_matches
        needs_system = not sleep_config_matches(data["unplug_delay_minutes"])
        if not needs_system:
            self.finish_save(data)
            return
        if not helper_available():
            QMessageBox.warning(self, "Administrator setup required",
                "The SurfaceCTL administrator helper must be installed once before changing the system timer.")
            return
        self.setEnabled(False)
        self.message.setText("Waiting for administrator approval…")
        self.admin_process = QProcess(self)
        self.admin_process.setProgram("/usr/bin/pkexec")
        self.admin_process.setArguments([str(HELPER), str(data["unplug_delay_minutes"])])
        self.admin_process.finished.connect(lambda code, status: self.admin_finished(data, code))
        self.admin_process.errorOccurred.connect(lambda error: self.admin_error())
        self.admin_process.start()

    def admin_error(self):
        if self.admin_process is None:
            return
        if self.admin_process.state() != QProcess.NotRunning:
            return
        self.admin_finished(None, -1)

    def admin_finished(self, data, code):
        if self.admin_process is None:
            return
        error = bytes(self.admin_process.readAllStandardError()).decode(errors="replace").strip()
        self.admin_process.deleteLater()
        self.admin_process = None
        self.setEnabled(True)
        from daemon import sleep_config_matches
        if code != 0 or data is None or not sleep_config_matches(data["unplug_delay_minutes"]):
            self.message.setText("Settings not applied. Administrator change was not confirmed.")
            QMessageBox.warning(self, "Settings not applied", error or "The administrator change was cancelled, failed, or overridden.")
            self.refresh_controls()
            return
        self.finish_save(data)

    def finish_save(self, data):
        try:
            from sleep_setup import generate
            generate(data)
            self.values = save(data)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Unable to save settings", str(exc))
            return
        self.on_saved(dict(self.values))
        self.message.setText("Settings saved and applied.")
        self.refresh_controls()
