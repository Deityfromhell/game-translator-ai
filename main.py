"""Game Translator AI — entry point and control panel."""
import os
import sys

# Keep screen coordinates and mss pixel coordinates identical (avoids offsets on HiDPI screens)
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")
os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "0")
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass

from PyQt5.QtCore import QObject, QTimer, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
                             QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QTextEdit, QVBoxLayout,
                             QWidget)

from capture import CaptureTarget, list_targets
from glossary_dialog import GlossaryDialog
from languages import LANGUAGES, PROFILES
from ocr_engine import OcrEngine, setup_tesseract
from overlay import InPlaceOverlay, OverlayWindow
from selector import BlockSelectorWindow
from settings import VERSION, load_settings, resource_dir, save_settings
from theme import DARK_THEME
from win_ocr import WINRT_AVAILABLE, WindowsOcr
from worker import AutoTranslationWorker, TranslationWorker

try:
    import keyboard
except Exception:
    keyboard = None

APP_TITLE = "Game Translator AI"
CUSTOM_PROFILE = "Custom"


class HotkeyBridge(QObject):
    """The keyboard library runs on its own thread; signals move the events to the Qt thread."""
    select_box = pyqtSignal()
    pause = pyqtSignal()
    toggle_overlay = pyqtSignal()
    quit = pyqtSignal()


class ControlPanel(QWidget):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.target = CaptureTarget.from_dict(self.settings.get("last_target"))
        self.region = self.settings.get("last_region")
        self.worker = None
        self.selector = None
        self.paused = False

        setup_tesseract(self.settings)
        self.overlay = OverlayWindow(self.settings)
        self.in_place = InPlaceOverlay(self.settings)   # auto mode: draws translations where the text is
        if self.settings.get("mode") == "box" or not self.settings.get("draw_in_place", True):
            self.overlay.show()

        self.setWindowTitle(f"{APP_TITLE} {VERSION}")
        icon = os.path.join(resource_dir(), "assets", "icon.ico")
        if os.path.isfile(icon):
            from PyQt5.QtGui import QIcon
            self.setWindowIcon(QIcon(icon))
        self.resize(500, 820)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        title = QLabel(f"🎮  {APP_TITLE}")
        title.setObjectName("title")
        subtitle = QLabel("Instantly translates the text on your game screen into any language")
        subtitle.setObjectName("subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # --- Language and translation ---
        grp_lang = QGroupBox("Language and translation")
        form = QFormLayout(grp_lang)
        self.cmb_source_lang = QComboBox()   # language of the text in the game (OCR)
        self.cmb_target_lang = QComboBox()   # language to translate into
        for name, google, tess in LANGUAGES:
            self.cmb_source_lang.addItem(name, tess)
            self.cmb_target_lang.addItem(name, google)
        self._select_data(self.cmb_source_lang, self.settings["ocr_language"])
        self._select_data(self.cmb_target_lang, self.settings["target_language"])
        self.cmb_engine = QComboBox()
        self.cmb_engine.addItem("Google Translate — free, fast", "google")
        self.cmb_engine.addItem("Claude AI — fast (Haiku)", "claude-haiku-5-5")
        self.cmb_engine.addItem("Claude AI — most natural (Sonnet)", "claude-sonnet-5-5")
        self._select_data(self.cmb_engine, "google" if self.settings["translation_engine"] == "google"
                          else self.settings["claude_model"])
        self.chk_original = QCheckBox("Also show the original text in the overlay")
        self.chk_original.setChecked(self.settings["overlay"].get("show_original", False))
        self.chk_original.toggled.connect(self._original_toggled)
        self.txt_api = QLineEdit(self.settings["anthropic_api_key"])
        self.txt_api.setEchoMode(QLineEdit.Password)
        self.txt_api.setPlaceholderText("Only for Claude (empty = ANTHROPIC_API_KEY)")
        form.addRow("Game language:", self.cmb_source_lang)
        form.addRow("Translate to:", self.cmb_target_lang)
        form.addRow("Translation engine:", self.cmb_engine)
        form.addRow("Anthropic API key:", self.txt_api)
        glossary_row = QHBoxLayout()
        self.cmb_glossary = QComboBox()
        self.cmb_glossary.setToolTip("How game-specific names and terms are translated")
        btn_glossary = QPushButton("📖 Edit")
        btn_glossary.clicked.connect(self._edit_glossary)
        glossary_row.addWidget(self.cmb_glossary, 1)
        glossary_row.addWidget(btn_glossary)
        self._fill_glossaries()
        form.addRow("Glossary:", glossary_row)
        form.addRow("", self.chk_original)
        layout.addWidget(grp_lang)

        # --- Mode ---
        grp_mode = QGroupBox("How should it work?")
        form_m = QFormLayout(grp_mode)
        self.cmb_mode = QComboBox()
        self.cmb_mode.addItem("Auto — finds the text by itself (recommended)", "auto")
        self.cmb_mode.addItem("Box mode — only the region I select", "box")
        self._select_data(self.cmb_mode, self.settings.get("mode", "auto"))
        self.cmb_filter = QComboBox()
        self.cmb_filter.addItem("Sentences only (dialogue, quest text)", "sentences")
        self.cmb_filter.addItem("All text (menus and buttons too)", "all")
        self._select_data(self.cmb_filter, self.settings.get("text_filter", "sentences"))
        self.cmb_ocr = QComboBox()
        self.cmb_ocr.addItem("Auto (use Windows OCR if available)", "auto")
        self.cmb_ocr.addItem("Windows OCR — fastest, lightest on CPU", "windows")
        self.cmb_ocr.addItem("Tesseract — works for every language, heavier", "tesseract")
        self._select_data(self.cmb_ocr, self.settings.get("ocr_engine", "auto"))
        self.chk_in_place = QCheckBox("Write the translation over the original text")
        self.chk_in_place.setChecked(self.settings.get("draw_in_place", True))
        self.cmb_mode.setToolTip("Auto: finds changing text on screen by itself and locks onto the dialogue box.\n"
                                 "Box mode: reads only the region you select (lightest).")
        self.cmb_filter.setToolTip("Sentences: health bars, scores and one-word HUD labels are skipped.")
        self.chk_in_place.setToolTip("When off, translations are shown in a single window.")
        form_m.addRow("Mode:", self.cmb_mode)
        form_m.addRow("What to translate:", self.cmb_filter)
        form_m.addRow("Text reader (OCR):", self.cmb_ocr)
        form_m.addRow("", self.chk_in_place)
        self.cmb_mode.currentIndexChanged.connect(lambda *_: self._update_source_label())
        layout.addWidget(grp_mode)

        # --- Screen ---
        grp_screen = QGroupBox("Screen to translate")
        screen_row = QHBoxLayout(grp_screen)
        self.cmb_screen = QComboBox()
        btn_refresh = QPushButton("⟳ Refresh")
        btn_refresh.clicked.connect(self._fill_screens)
        self.cmb_screen.currentIndexChanged.connect(self._screen_changed)
        screen_row.addWidget(self.cmb_screen, 1)
        screen_row.addWidget(btn_refresh)
        layout.addWidget(grp_screen)

        # --- Performance ---
        grp_perf = QGroupBox("Performance")
        form_p = QFormLayout(grp_perf)
        self.cmb_profile = QComboBox()
        self.cmb_profile.addItems(list(PROFILES) + [CUSTOM_PROFILE])
        self.spn_interval = QSpinBox()
        self.spn_interval.setRange(150, 5000)
        self.spn_interval.setSingleStep(100)
        self.spn_interval.setSuffix(" ms")
        self.spn_scale = QDoubleSpinBox()
        self.spn_scale.setRange(0.5, 3.0)
        self.spn_scale.setSingleStep(0.25)
        self.spn_scale.setSuffix(" x")
        self.spn_stability = QSpinBox()
        self.spn_stability.setRange(1, 5)
        self.spn_threshold = QDoubleSpinBox()
        self.spn_threshold.setRange(0.0, 30.0)
        self.spn_threshold.setSingleStep(0.5)
        self.spn_threads = QSpinBox()
        self.spn_threads.setRange(1, 8)
        form_p.addRow("Profile:", self.cmb_profile)
        form_p.addRow("Scan interval:", self.spn_interval)
        form_p.addRow("OCR upscaling (quality):", self.spn_scale)
        form_p.addRow("Stability (scans):", self.spn_stability)
        form_p.addRow("Change threshold:", self.spn_threshold)
        form_p.addRow("OCR CPU cores:", self.spn_threads)
        self.spn_interval.setToolTip("How often the screen is read. Higher = less CPU, slower translation.")
        self.spn_scale.setToolTip("The image is enlarged before OCR. 2x is good for small text; 1x on weak PCs.")
        self.spn_stability.setToolTip("How many scans the text must stay the same before it is translated "
                                      "(waits for text animations).")
        self.spn_threshold.setToolTip("OCR is skipped if the screen changed less than this. Higher = less CPU.")
        self.spn_threads.setToolTip("CPU cores Tesseract may use. 1 is recommended and won't slow the game.")
        self._load_perf_fields()
        self.cmb_profile.setCurrentText(self.settings.get("performance_profile", "Medium"))
        self.cmb_profile.currentTextChanged.connect(self._profile_changed)
        for w in (self.spn_interval, self.spn_stability, self.spn_threads):
            w.valueChanged.connect(self._make_custom)
        for w in (self.spn_scale, self.spn_threshold):
            w.valueChanged.connect(self._make_custom)
        layout.addWidget(grp_perf)

        self.lbl_source = QLabel()
        self.lbl_source.setObjectName("source")
        layout.addWidget(self.lbl_source)

        row = QHBoxLayout()
        self.btn_box = QPushButton("🔍  Select box (optional)")
        self.btn_start = QPushButton("▶  Start / Apply")
        self.btn_start.setObjectName("primary")
        row.addWidget(self.btn_box)
        row.addWidget(self.btn_start)
        layout.addLayout(row)

        row2 = QHBoxLayout()
        self.btn_pause = QPushButton("⏸  Pause")
        self.btn_hide = QPushButton("👁  Overlay")
        self.btn_quit = QPushButton("Quit")
        self.btn_quit.setObjectName("danger")
        for b in (self.btn_pause, self.btn_hide, self.btn_quit):
            row2.addWidget(b)
        layout.addLayout(row2)

        self.lbl_status = QLabel("Ready")
        self.lbl_status.setObjectName("status")
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)
        layout.addWidget(QLabel("Last text read:"))
        self.txt_original = QTextEdit()
        self.txt_original.setReadOnly(True)
        layout.addWidget(self.txt_original)

        self.btn_box.clicked.connect(self.select_box)
        self.btn_start.clicked.connect(self.start)
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_hide.clicked.connect(self.toggle_overlay)
        self.btn_quit.clicked.connect(self.close)

        self._setup_hotkeys()
        self._fill_screens()
        self._update_source_label()

        if not OcrEngine.tesseract_available() and not WINRT_AVAILABLE:
            QMessageBox.warning(self, "Tesseract not found",
                                "Tesseract OCR is not installed or not on PATH.\n"
                                "Windows: install it from https://github.com/UB-Mannheim/tesseract/wiki,\n"
                                "then put C:\\Program Files\\Tesseract-OCR\\tesseract.exe\n"
                                "into the 'tesseract_path' field of config.json.")

    # ---------- Hotkeys ----------
    def _setup_hotkeys(self):
        if keyboard is None:
            return
        self.bridge = HotkeyBridge()
        self.bridge.select_box.connect(self.select_box)
        self.bridge.pause.connect(self.toggle_pause)
        self.bridge.toggle_overlay.connect(self.toggle_overlay)
        self.bridge.quit.connect(self.close)
        keys = self.settings["hotkeys"]
        try:
            for name in ("select_box", "pause", "toggle_overlay", "quit"):
                keyboard.add_hotkey(keys[name], getattr(self.bridge, name).emit)
        except Exception as e:
            self.lbl_status.setText(f"Could not set up hotkeys: {e}")

    # ---------- Settings ----------
    def _save_form(self):
        engine = self.cmb_engine.currentData()
        self.settings["translation_engine"] = "google" if engine == "google" else "claude"
        if engine != "google":
            self.settings["claude_model"] = engine
        self.settings["overlay"]["show_original"] = self.chk_original.isChecked()
        self.settings["target_language"] = self.cmb_target_lang.currentData()
        self.settings["ocr_language"] = self.cmb_source_lang.currentData()
        self.settings["performance_profile"] = self.cmb_profile.currentText()
        self.settings["scan_interval_ms"] = self.spn_interval.value()
        self.settings["ocr_scale"] = self.spn_scale.value()
        self.settings["stability_count"] = self.spn_stability.value()
        self.settings["change_threshold"] = self.spn_threshold.value()
        self.settings["ocr_threads"] = self.spn_threads.value()
        self.settings["anthropic_api_key"] = self.txt_api.text().strip()
        self.settings["mode"] = self.cmb_mode.currentData()
        self.settings["text_filter"] = self.cmb_filter.currentData()
        self.settings["ocr_engine"] = self.cmb_ocr.currentData()
        self.settings["draw_in_place"] = self.chk_in_place.isChecked()
        self.settings["active_glossary"] = self.cmb_glossary.currentData() or ""
        self.settings["last_target"] = self.target.to_dict() if self.target else None
        self.settings["last_region"] = self.region
        save_settings(self.settings)

    def _fill_glossaries(self):
        self.cmb_glossary.clear()
        self.cmb_glossary.addItem("None", "")
        for name, terms in sorted(self.settings.get("glossaries", {}).items()):
            self.cmb_glossary.addItem(f"{name} ({len(terms)} term{'' if len(terms) == 1 else 's'})", name)
        self._select_data(self.cmb_glossary, self.settings.get("active_glossary", ""))

    def _edit_glossary(self):
        dialog = GlossaryDialog(self.settings.get("glossaries", {}), self.cmb_glossary.currentData() or "", self)
        if not dialog.exec_():
            return
        self.settings["glossaries"] = dialog.glossaries
        self.settings["active_glossary"] = dialog.selected
        self._fill_glossaries()
        self._save_form()
        if self.worker and self.worker.isRunning():
            self.start()  # continue translating with the new glossary
        self.lbl_status.setText("Glossary saved")

    def _update_source_label(self):
        source = self.target.name if self.target else "not selected"
        if self._is_auto():
            region = "automatic (no box needed)"
        else:
            region = (f"{self.region['width']}x{self.region['height']} @ ({self.region['left']},{self.region['top']})"
                      if self.region else "not selected")
        self.lbl_source.setText(f"Source: {source}\nText region: {region}")

    def _is_auto(self):
        return getattr(self, "cmb_mode", None) is not None and self.cmb_mode.currentData() == "auto"

    # ---------- Flow ----------
    @staticmethod
    def _select_data(cmb, data):
        i = cmb.findData(data)
        if i >= 0:
            cmb.setCurrentIndex(i)

    def _fill_screens(self):
        self.targets = list_targets()
        self.cmb_screen.blockSignals(True)
        self.cmb_screen.clear()
        selected = 0
        for i, t in enumerate(self.targets):
            self.cmb_screen.addItem(t.name)
            if self.target and t.kind == self.target.kind and t.monitor_no == self.target.monitor_no \
                    and t.window_title == self.target.window_title:
                selected = i
        self.cmb_screen.setCurrentIndex(selected)
        self.cmb_screen.blockSignals(False)
        if self.targets:
            self.target = self.targets[selected]
        self._update_source_label()

    def _screen_changed(self, i):
        if 0 <= i < len(self.targets):
            new = self.targets[i]
            if self.target != new:
                self.target = new
                self.region = None  # the old region belongs to another screen
                self._update_source_label()

    def _load_perf_fields(self, source=None):
        s = source or self.settings
        fields = (self.spn_interval, self.spn_scale, self.spn_stability, self.spn_threshold, self.spn_threads)
        for w in fields:
            w.blockSignals(True)
        self.spn_interval.setValue(int(s["scan_interval_ms"]))
        self.spn_scale.setValue(float(s["ocr_scale"]))
        self.spn_stability.setValue(int(s["stability_count"]))
        self.spn_threshold.setValue(float(s["change_threshold"]))
        self.spn_threads.setValue(int(s["ocr_threads"]))
        for w in fields:
            w.blockSignals(False)

    def _profile_changed(self, name):
        if name in PROFILES:
            self._load_perf_fields(PROFILES[name])

    def _make_custom(self, *_):
        self.cmb_profile.blockSignals(True)
        self.cmb_profile.setCurrentText(CUSTOM_PROFILE)
        self.cmb_profile.blockSignals(False)

    def _original_toggled(self, value):
        self.overlay.show_original = value
        self.overlay.original.setVisible(value)
        self.overlay.adjustSize()

    def _check_language_pack(self):
        """Is the OCR pack for the selected game language installed? (Windows OCR's pack is enough if it's used.)"""
        lang = self.cmb_source_lang.currentData()
        ocr_choice = self.cmb_ocr.currentData()
        if ocr_choice != "tesseract" and WindowsOcr.create(lang) is not None:
            return True
        if ocr_choice == "windows":
            message = ("Windows OCR is not available on this computer." if not WINRT_AVAILABLE else
                       "The OCR pack for this language is not installed in Windows.\nSettings > Time & language > "
                       "Language & region > add the language (including Optical character recognition).")
            QMessageBox.information(self, "Windows OCR", message + "\n\nTesseract will be used for now.")
        installed = OcrEngine.installed_languages()
        if installed and lang not in installed:
            QMessageBox.warning(self, "Language pack missing",
                                f"The Tesseract language pack '{lang}' is not installed.\n"
                                f"Installed: {', '.join(sorted(installed))}\n\n"
                                f"Download {lang}.traineddata from https://github.com/tesseract-ocr/tessdata_fast "
                                "and put it into Tesseract's 'tessdata' folder.")
            return False
        return True

    def select_box(self):
        if self.target is None:
            QMessageBox.warning(self, "No screen", "Choose the screen to translate first.")
            return
        if not self._check_language_pack():
            return
        self._save_form()
        self.lbl_status.setText("Looking for text blocks...")
        QApplication.processEvents()
        try:
            self.selector = BlockSelectorWindow.create(self.settings, self.target, [self, self.overlay])
        except Exception as e:
            QMessageBox.critical(self, "Error", f"No blocks found: {e}")
            return
        self.selector.region_selected.connect(self._region_selected)
        self.selector.show()
        self.selector.activateWindow()
        self.lbl_status.setText("Select a text block")

    def _region_selected(self, region):
        self.region = region
        self._select_data(self.cmb_mode, "box")   # selecting a box means the user wants box mode
        if self.worker and not isinstance(self.worker, TranslationWorker):
            self._stop_worker()
        self._update_source_label()
        self._save_form()
        self.overlay.place_below(region, QApplication.screenAt(self.overlay.pos()) or QApplication.primaryScreen())
        if self.worker and self.worker.isRunning():
            self.worker.set_region(region)
        else:
            self.start()

    def start(self):
        if self._is_auto():
            self._start_auto()
            return
        if not self.region:
            self.select_box()
            return
        if not self._check_language_pack():
            return
        self._save_form()
        self._stop_worker()
        self.overlay.show()
        self.worker = TranslationWorker(self.settings, self.region)
        self.worker.translation_ready.connect(self._translation_arrived)
        self.worker.status.connect(self.lbl_status.setText)
        self.worker.start()
        self.paused = False
        self.btn_pause.setText("⏸  Pause")

    def _start_auto(self):
        if self.target is None:
            QMessageBox.warning(self, "No screen", "Choose the screen to translate first.")
            return
        if not self._check_language_pack():
            return
        self._save_form()
        self._stop_worker()
        if self.chk_in_place.isChecked():
            self.overlay.hide()
            self.in_place.show()
        else:
            self.in_place.hide()
            self.overlay.show()
        self.worker = AutoTranslationWorker(self.settings, self.target)
        self.worker.blocks_ready.connect(self._blocks_arrived)
        self.worker.area_changed.connect(self.in_place.set_area)
        self.worker.status.connect(self.lbl_status.setText)
        self._update_excluded()
        self.worker.start()
        if not hasattr(self, "_excluded_timer"):
            self._excluded_timer = QTimer(self)
            self._excluded_timer.timeout.connect(self._update_excluded)
        self._excluded_timer.start(1000)
        self.paused = False
        self.btn_pause.setText("⏸  Pause")

    def _update_excluded(self):
        """Tell the worker where our own windows are, so the text on them isn't translated."""
        if not isinstance(self.worker, AutoTranslationWorker):
            return
        areas = []
        if self.isVisible() and not self.isMinimized():
            g = self.frameGeometry()
            areas.append((g.x(), g.y(), g.width(), g.height()))
        if self.overlay.isVisible() and not self.overlay.hidden_from_capture:
            g = self.overlay.geometry()
            areas.append((g.x(), g.y(), g.width(), g.height()))
        if self.in_place.isVisible() and not self.in_place.hidden_from_capture:
            areas.extend(self.in_place.label_areas())
        self.worker.excluded_areas = areas

    def _blocks_arrived(self, blocks):
        if blocks:
            self.txt_original.setPlainText("\n\n".join(b["original"] for b in blocks))
        if self.chk_in_place.isChecked():
            self.in_place.show_blocks(blocks)
        elif blocks:
            # Single window: the dialogue box first, then the latest translation
            b = max(blocks, key=lambda b: (b["dialogue"], b["time"]))
            self.overlay.set_text(b["translation"], b["original"])

    def _translation_arrived(self, original, translation):
        self.txt_original.setPlainText(original)
        self.overlay.set_text(translation, original)

    def toggle_pause(self):
        if not self.worker:
            return
        self.paused = not self.paused
        self.worker.pause(self.paused)
        self.btn_pause.setText("▶  Resume" if self.paused else "⏸  Pause")
        self.lbl_status.setText("Paused" if self.paused else "Translation active")

    def toggle_overlay(self):
        target = self.in_place if isinstance(self.worker, AutoTranslationWorker) and self.chk_in_place.isChecked() \
            else self.overlay
        target.setVisible(not target.isVisible())

    def _stop_worker(self):
        if self.worker:
            self.worker.stop()
            self.worker.wait(3000)
            self.worker = None
        self.in_place.clear()
        self.in_place.hide()

    def closeEvent(self, e):
        self._save_form()
        self._stop_worker()
        if keyboard is not None:
            try:
                keyboard.unhook_all_hotkeys()
            except Exception:
                pass
        self.overlay.close()
        self.in_place.close()
        e.accept()
        QApplication.quit()


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(DARK_THEME)
    panel = ControlPanel()
    panel.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
