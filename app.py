import os
import stat
import sys
from time import monotonic
import shutil
import json
from pathlib import Path
from dataclasses import dataclass

from PySide6.QtCore import Qt, QThread, Signal, QTimer, QDir
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor, QFontDatabase
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFileDialog,
    QPlainTextEdit,
    QSizePolicy,
    QProgressBar,
    QMessageBox,
    QCheckBox,
    QSpinBox,
    QComboBox,
)

APP_NAME = "BackupDrop"
CONFIG_FILE = Path.home() / ".backupdrop_config.json"
ICON_FILE = Path(__file__).parent / "assets" / "icon.png"


@dataclass
class SyncStats:
    copied: int = 0
    updated: int = 0
    skipped: int = 0
    errors: int = 0


def make_icon_pixmap():
    """Icône unique utilisée partout : barre custom + icône de fenêtre."""
    if ICON_FILE.exists():
        return QPixmap(str(ICON_FILE))

    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor("#f5f5f5"), 5))
    painter.drawRoundedRect(8, 12, 32, 26, 6, 6)
    painter.drawRoundedRect(24, 26, 32, 26, 6, 6)
    painter.drawLine(38, 25, 50, 25)
    painter.drawLine(50, 25, 44, 19)
    painter.drawLine(50, 25, 44, 31)
    painter.end()

    return pixmap


def is_link(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == 0xA0000003


def distinct_folders(source, destination):
    return (source != destination and source not in destination.parents
            and destination not in source.parents)


def walk_tree(root):
    def fail(error):
        raise error

    for directory, dirs, files in os.walk(root, followlinks=False, onerror=fail):
        folder = Path(directory)
        if any(is_link(folder / name) for name in dirs + files):
            raise ValueError("Lien symbolique ou jonction détecté : opération arrêtée par sécurité.")
        yield folder, dirs, files


class SyncWorker(QThread):
    log = Signal(str)
    progress = Signal(int)
    completed = Signal(object)

    def __init__(self, source: str, destination: str, mirror_mode: bool = False):
        super().__init__()
        self.source = Path(source)
        self.destination = Path(destination)
        self.mirror_mode = mirror_mode
        self.stats = SyncStats()

    def should_copy(self, src_file: Path, dst_file: Path) -> str | None:
        if not dst_file.exists():
            return "new"

        src_stat = src_file.stat()
        dst_stat = dst_file.stat()

        if src_stat.st_size != dst_stat.st_size:
            return "updated"

        if src_stat.st_mtime > dst_stat.st_mtime + 1:
            return "updated"

        return None

    def run(self):
        self.log.emit(f"SOURCE      : {self.source}")
        self.log.emit(f"COPIE       : {self.destination}")
        self.log.emit(f"MODE MIROIR : {'OUI' if self.mirror_mode else 'NON'}")
        self.log.emit("")

        if not self.source.exists():
            self.stats.errors += 1
            self.log.emit("ERREUR : le dossier source n'existe pas.")
            self.completed.emit(self.stats)
            return

        if not self.source.is_dir():
            self.stats.errors += 1
            self.log.emit("ERREUR : la source n'est pas un dossier.")
            self.completed.emit(self.stats)
            return

        try:
            self.source, self.destination = self.source.resolve(), self.destination.resolve()
            if not distinct_folders(self.source, self.destination):
                raise ValueError("Choisir deux dossiers distincts, sans imbrication.")
            self.destination.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            self.stats.errors += 1
            self.log.emit(f"ERREUR : impossible de créer le dossier copie → {e}")
            self.completed.emit(self.stats)
            return

        try:
            files = [d / n for d, _, names in walk_tree(self.source) for n in names]
            # Reject existing redirects before any writes or mirror deletions.
            if self.mirror_mode:
                for _ in walk_tree(self.destination):
                    pass
        except (OSError, ValueError) as e:
            self.stats.errors += 1
            self.log.emit(f"Vérification interrompue : {e}")
            self.completed.emit(self.stats)
            return
        total = len(files)

        self.log.emit(f"FICHIERS TROUVÉS : {total}")
        self.log.emit("")

        if total == 0:
            self.log.emit("Aucun fichier trouvé dans le dossier source.")
            self.progress.emit(100)
            self.completed.emit(self.stats)
            return

        for index, src_file in enumerate(files, start=1):
            rel_path = src_file.relative_to(self.source)
            dst_file = self.destination / rel_path

            try:
                path_parts = [self.destination / Path(*rel_path.parts[:i])
                              for i in range(1, len(rel_path.parts) + 1)]
                if any((p.exists() or p.is_symlink()) and is_link(p) for p in path_parts):
                    raise ValueError("Lien symbolique ou jonction dans la destination.")
                if not dst_file.resolve().is_relative_to(self.destination):
                    raise ValueError("Destination en dehors du dossier choisi.")
                reason = self.should_copy(src_file, dst_file)

                if reason is None:
                    self.stats.skipped += 1
                else:
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dst_file)

                    if reason == "new":
                        self.stats.copied += 1
                        self.log.emit(f"COPIÉ      {rel_path}")
                    else:
                        self.stats.updated += 1
                        self.log.emit(f"MIS À JOUR {rel_path}")

            except Exception as e:
                self.stats.errors += 1
                self.log.emit(f"ERREUR     {rel_path} → {e}")

            self.progress.emit(int(index / total * 100))

        if self.mirror_mode and not self.stats.errors:
            self.log.emit("")
            self.log.emit("MODE MIROIR : nettoyage de la copie…")
            self.clean_destination()
        elif self.mirror_mode:
            self.log.emit("Nettoyage miroir ignoré : des fichiers n’ont pas pu être copiés.")

        self.completed.emit(self.stats)

    def clean_destination(self):
        try:
            tree = list(walk_tree(self.destination))
            destination_files = [d / n for d, _, names in tree for n in names]

            for dst_file in destination_files:
                rel_path = dst_file.relative_to(self.destination)
                src_file = self.source / rel_path

                if not src_file.exists():
                    try:
                        dst_file.unlink()
                        self.log.emit(f"SUPPRIMÉ   {rel_path}")
                    except Exception as e:
                        self.stats.errors += 1
                        self.log.emit(f"ERREUR DEL {rel_path} → {e}")

            destination_dirs = sorted(
                [d / n for d, names, _ in tree for n in names],
                key=lambda p: len(p.parts),
                reverse=True,
            )

            for folder in destination_dirs:
                try:
                    folder.rmdir()
                except OSError:
                    pass
                except Exception as e:
                    self.stats.errors += 1
                    rel_path = folder.relative_to(self.destination)
                    self.log.emit(f"ERREUR DIR {rel_path} → {e}")

        except Exception as e:
            self.stats.errors += 1
            self.log.emit(f"ERREUR MIROIR → {e}")


class DropZone(QPushButton):
    path_changed = Signal(str)

    def __init__(self, title: str, index: str):
        super().__init__()
        self.title, self.path = title, ""
        self.setObjectName("drop")
        self.setAccessibleName(f"Choisir le dossier {title.lower()}")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(210, 118)
        self.caption = QLabel(f"{index}   /   {title.upper()}", objectName="eyebrow")
        self.short_path = QLabel("Glisser un dossier ici", objectName="dropHeadline")
        self.short_path.setTextFormat(Qt.PlainText)
        self.hint = QLabel("ou cliquer pour le choisir", objectName="muted")
        for label in (self.caption, self.short_path, self.hint):
            label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.short_path.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 13)
        layout.setSpacing(4)
        layout.addWidget(self.caption)
        layout.addStretch()
        layout.addWidget(self.short_path)
        layout.addWidget(self.hint)
        self.clicked.connect(self.choose)

    def choose(self):
        folder = QFileDialog.getExistingDirectory(self, f"Dossier {self.title.lower()}", self.path)
        if folder:
            self.set_path(folder)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_path_label()

    def update_path_label(self):
        if self.path:
            text = QDir.toNativeSeparators(self.path)
            self.short_path.setText(self.short_path.fontMetrics().elidedText(
                text, Qt.ElideMiddle, max(120, self.width() - 35)))

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).is_dir():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if len(urls) == 1 and urls[0].isLocalFile():
            path = Path(urls[0].toLocalFile())
            if path.is_dir():
                self.set_path(str(path))
                event.acceptProposedAction()

    def set_path(self, path: str):
        self.path = path
        self.update_path_label()
        self.hint.setText("Dossier sélectionné · cliquer pour changer")
        self.setToolTip(path)
        self.setAccessibleDescription(path)
        self.path_changed.emit(path)


STYLE = """
QWidget { background: #101010; color: #f5f5f5; font-size: 14px; }
QLabel { background: transparent; }
QLabel#wordmark { font-size: 36px; font-weight: 700; }
QLabel#dropHeadline { font-size: 17px; font-weight: 600; }
QLabel#eyebrow { color: #bcbcbc; font-size: 11px; font-weight: 700; }
QLabel#muted { color: #bcbcbc; font-size: 12px; }
QLabel#badge { border: 1px solid #555; border-radius: 13px; padding: 5px 10px; color: #e0e0e0; }
QPushButton { padding: 8px 14px; background: #191919; border: 1px solid #555; border-radius: 9px; }
QPushButton:hover { background: #262626; border-color: #aaa; }
QPushButton:focus, QComboBox:focus, QSpinBox:focus { border: 2px solid #fff; }
QPushButton#drop { background: #171717; border: 1px dashed #777; border-radius: 12px; padding: 0px; }
QPushButton#drop:hover, QPushButton#drop:focus { border: 2px solid #fff; background: #202020; }
QPushButton#drop:disabled { border-color: #555; }
QPushButton#primary { background: #f5f5f5; color: #101010; font-weight: 700; padding: 11px 16px; }
QPushButton#primary:hover { background: #dcdcdc; }
QPushButton#primary:focus { border: 2px solid #888; }
QPushButton#primary:disabled { background: #353535; color: #ddd; }
QWidget#options { background: #191919; border: 1px solid #444; border-radius: 9px; }
QLabel#caution { background: #262626; border-left: 3px solid #eee; padding: 7px 9px; }
QSpinBox, QComboBox { background: #222; color: #fff; border: 1px solid #666; border-radius: 6px; padding: 5px; }
QComboBox QAbstractItemView { background: #202020; color: #fff; selection-background-color: #555; }
QCheckBox { background: transparent; spacing: 8px; }
QCheckBox:focus { border: 1px solid #ddd; }
QProgressBar { min-height: 7px; max-height: 7px; background: #333; border: 0; border-radius: 3px; }
QProgressBar::chunk { background: #eee; border-radius: 3px; }
QPlainTextEdit { background: #171717; color: #e9e9e9; border: 1px solid #444; border-radius: 9px; padding: 8px; }
"""


class BackupDropApp(QWidget):
    def __init__(self):
        super().__init__()
        self.worker = None
        self.auto_due = 0.0
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self.check_auto_backup)
        self.setWindowTitle(APP_NAME)
        self.resize(740, 585)
        self.setMinimumSize(555, 505)
        self.setWindowIcon(QIcon(make_icon_pixmap()))
        self.setStyleSheet(STYLE)

        self.source_zone = DropZone("Source", "01")
        self.destination_zone = DropZone("Destination", "02")

        self.options_button = QPushButton("Réglages  +")
        self.options_button.setCheckable(True)
        self.options_button.clicked.connect(self.toggle_options)
        self.sync_button = QPushButton("Sauvegarder")
        self.sync_button.setObjectName("primary")
        self.sync_button.clicked.connect(self.start_sync)

        self.options_panel = QWidget(objectName="options")
        self.options_panel.hide()
        self.mirror_checkbox = QCheckBox("Mode miroir")
        self.mirror_checkbox.toggled.connect(self.update_mirror_warning)
        self.mirror_warning = QLabel(
            "Le mode miroir supprime de la destination les fichiers absents de la source.",
            objectName="caution")
        self.mirror_warning.setWordWrap(True)
        self.mirror_warning.hide()

        self.auto_checkbox = QCheckBox("Sauvegarde automatique")
        self.auto_checkbox.toggled.connect(self.update_auto_backup)
        self.auto_interval = QSpinBox()
        self.auto_interval.setValue(30)
        self.auto_interval.setAccessibleName("Intervalle")
        self.auto_interval.valueChanged.connect(self.update_auto_backup)
        self.auto_unit = QComboBox()
        self.auto_unit.setAccessibleName("Unité de l’intervalle")
        self.auto_unit.addItems(["minutes", "heures", "jours"])
        self.auto_unit.currentIndexChanged.connect(self.update_auto_unit_limits)
        self.update_auto_unit_limits()

        auto = QHBoxLayout()
        auto.addWidget(self.auto_checkbox)
        auto.addStretch()
        auto.addWidget(self.auto_interval)
        auto.addWidget(self.auto_unit)
        options = QVBoxLayout(self.options_panel)
        options.setContentsMargins(13, 10, 13, 10)
        options.addWidget(self.mirror_checkbox)
        options.addWidget(self.mirror_warning)
        options.addLayout(auto)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Progression de la sauvegarde")
        self.set_progress(0)
        self.log_box = QPlainTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.log_box.setPlaceholderText("Les opérations de sauvegarde s’afficheront ici.")
        self.log_box.setAccessibleName("Journal")
        self.status = QLabel("Prêt", objectName="badge")
        self.percent = QLabel("0 %", objectName="muted")

        heading = QHBoxLayout()
        heading.addWidget(QLabel("UTILITAIRE DE SAUVEGARDE", objectName="eyebrow"))
        heading.addStretch()
        heading.addWidget(self.status)
        zones = QHBoxLayout()
        zones.setSpacing(12)
        zones.addWidget(self.source_zone, 1)
        zones.addWidget(self.destination_zone, 1)
        actions = QHBoxLayout()
        actions.addWidget(self.options_button)
        actions.addStretch()
        actions.addWidget(self.sync_button)
        log_heading = QHBoxLayout()
        log_heading.addWidget(QLabel("JOURNAL", objectName="eyebrow"))
        log_heading.addStretch()
        log_heading.addWidget(self.percent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 17, 24, 20)
        layout.setSpacing(10)
        layout.addLayout(heading)
        layout.addWidget(QLabel(APP_NAME, objectName="wordmark"))
        layout.addWidget(QLabel("Copie incrémentale d’un dossier vers un autre.", objectName="muted"))
        layout.addSpacing(4)
        layout.addLayout(zones)
        layout.addLayout(actions)
        layout.addWidget(self.options_panel)
        layout.addSpacing(3)
        layout.addLayout(log_heading)
        layout.addWidget(self.progress)
        layout.addWidget(self.log_box, 1)
        self.load_config()
        self.source_zone.path_changed.connect(self.save_config)
        self.destination_zone.path_changed.connect(self.save_config)

    def set_progress(self, value):
        self.progress.setValue(value)
        if hasattr(self, "percent"):
            self.percent.setText(f"{value} %")

    def update_mirror_warning(self, enabled):
        self.mirror_warning.setVisible(enabled)
        self.update_options_label()

    def update_options_label(self):
        mark = "−" if self.options_button.isChecked() else "+"
        text = "Réglages · Miroir actif" if self.mirror_checkbox.isChecked() else "Réglages "
        self.options_button.setText(f"{text} {mark}")

    def toggle_options(self, enabled):
        self.options_panel.setVisible(enabled)
        self.update_options_label()

    def check_auto_backup(self):
        if monotonic() >= self.auto_due:
            self.update_auto_backup()
            self.start_auto_sync()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.status.setText("Sauvegarde en cours")
            event.ignore()
        else:
            super().closeEvent(event)

    def load_config(self):
        if not CONFIG_FILE.exists():
            return

        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            source = data.get("source", "")
            destination = data.get("destination", "")

            if source and Path(source).exists():
                self.source_zone.set_path(source)
            if destination:
                self.destination_zone.set_path(destination)
        except Exception:
            pass

    def save_config(self):
        data = {
            "source": self.source_zone.path,
            "destination": self.destination_zone.path,
        }
        try:
            CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except OSError:
            self.add_log("Impossible d’enregistrer le dernier choix de dossiers.")

    def update_auto_unit_limits(self):
        unit = self.auto_unit.currentText()
        current_value = self.auto_interval.value()

        if unit == "minutes":
            self.auto_interval.setRange(1, 120)
            self.auto_interval.setSuffix(" min")
            if current_value > 120:
                self.auto_interval.setValue(120)

        elif unit == "heures":
            self.auto_interval.setRange(1, 24)
            self.auto_interval.setSuffix(" h")
            if current_value > 24:
                self.auto_interval.setValue(24)

        else:
            self.auto_interval.setRange(1, 365)
            self.auto_interval.setSuffix(" j")
            if current_value > 365:
                self.auto_interval.setValue(365)

        self.update_auto_backup()

    def update_auto_backup(self):
        if self.auto_checkbox.isChecked():
            scale = {"minutes": 60, "heures": 3600, "jours": 86400}
            self.auto_due = monotonic() + self.auto_interval.value() * scale[self.auto_unit.currentText()]
            # QTimer uses a signed millisecond interval; 365 days cannot fit.
            self.auto_timer.start(1000)
        else:
            self.auto_timer.stop()

    def start_auto_sync(self):
        if self.worker and self.worker.isRunning():
            self.add_log("AUTO : sauvegarde ignorée, une sauvegarde est déjà en cours.")
            return

        self.add_log("")
        self.add_log("AUTO : lancement de la sauvegarde automatique…")
        self.start_sync()

    def start_sync(self):
        source = self.source_zone.path
        destination = self.destination_zone.path

        if not source or not destination:
            QMessageBox.warning(self, "Dossiers manquants", "Choisis un dossier source et un dossier copie.")
            return

        source_path = Path(source).resolve()
        destination_path = Path(destination).resolve()

        if self.worker and self.worker.isRunning():
            return
        if not distinct_folders(source_path, destination_path):
            QMessageBox.warning(self, "Dossiers incompatibles",
                                "Choisis deux dossiers distincts, sans imbrication.")
            return

        self.log_box.clear()
        self.set_progress(0)
        self.sync_button.setEnabled(False)
        self.sync_button.setText("Sauvegarde en cours…")
        self.status.setText("En cours")
        for widget in (self.source_zone, self.destination_zone, self.options_panel):
            widget.setEnabled(False)

        self.worker = SyncWorker(
            str(source_path),
            str(destination_path),
            self.mirror_checkbox.isChecked(),
        )
        self.worker.log.connect(self.add_log)
        self.worker.progress.connect(self.set_progress)
        self.worker.completed.connect(self.sync_finished)
        self.worker.start()

    def add_log(self, text: str):
        self.log_box.appendPlainText(text)

    def sync_finished(self, stats: SyncStats):
        self.sync_button.setEnabled(True)
        self.sync_button.setText("Sauvegarder")
        for widget in (self.source_zone, self.destination_zone, self.options_panel):
            widget.setEnabled(True)
        if not stats.errors:
            self.set_progress(100)
        self.status.setText("Terminé avec erreurs" if stats.errors else "Terminé")

        self.add_log("")
        self.add_log("--- TERMINÉ ---")
        self.add_log(f"Copiés    : {stats.copied}")
        self.add_log(f"Mis à jour: {stats.updated}")
        self.add_log(f"Ignorés   : {stats.skipped}")
        self.add_log(f"Erreurs   : {stats.errors}")


def packaging_smoke_test(report_path):
    """Exercise the frozen GUI and its real worker without touching user folders."""
    import tempfile
    import time

    global CONFIG_FILE
    with tempfile.TemporaryDirectory(prefix="backupdrop-smoke-") as tmp:
        root = Path(tmp)
        CONFIG_FILE = root / "config.json"
        source, destination = root / "source", root / "destination"
        source.mkdir()
        destination.mkdir()
        payload = b"BackupDrop portable smoke test"
        (source / "sample.txt").write_bytes(payload)
        qt = QApplication(["BackupDrop"])
        qt.setStyle("Fusion")
        window = BackupDropApp()
        window.show()
        qt.processEvents()
        window.source_zone.set_path(str(source))
        window.destination_zone.set_path(str(destination))
        window.sync_button.click()
        deadline = time.monotonic() + 10
        while not window.sync_button.isEnabled() and time.monotonic() < deadline:
            qt.processEvents()
            time.sleep(0.01)
        if not window.worker or not window.worker.wait(1000):
            raise RuntimeError("Backup worker did not finish")
        if (destination / "sample.txt").read_bytes() != payload or window.percent.text() != "100 %":
            raise RuntimeError("Packaged backup failed")
        window.close()
    report_path.write_text("OK\n", encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--packaging-smoke-test"]:
        import os
        report = os.environ.get("BACKUPDROP_SMOKE_REPORT")
        if not report:
            sys.exit(2)
        packaging_smoke_test(Path(report))
        sys.exit(0)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = BackupDropApp()
    window.show()
    sys.exit(app.exec())
