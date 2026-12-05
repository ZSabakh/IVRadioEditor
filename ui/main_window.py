from PySide6.QtWidgets import QMainWindow, QStackedWidget, QMessageBox

from ui.pages.intro import IntroPage
from ui.pages.radio_select import RadioSelectPage
from ui.pages.song_select import SongSelectPage
from ui.pages.replace import ReplacePage
from ui.pages.progress import ProgressPage
from audio_utils import replace_special_audio, update_song_duration
from utils import install_ffmpeg, check_ffmpeg
from replacement_strategy import DirectReplacementStrategy, FusionFixReplacementStrategy
from radio_archive import RadioParser, check_archive_layout, replace_archive_entry
from station_changes import StationChanges, record_replacement
import hashlib
import os
import shutil
import tempfile
from PySide6.QtCore import QLockFile, QThread, Signal


class ReplaceSongWorker(QThread):
    progress = Signal(int)
    completed = Signal()
    cancelled = Signal()
    error = Signal(str)

    def __init__(self, gtaiv_path, selected_radio, selected_song, new_song_path, use_direct):
        super().__init__()
        self.gtaiv_path = gtaiv_path
        self.selected_radio = selected_radio
        self.selected_song = selected_song
        self.new_song_path = new_song_path
        self.use_direct = use_direct

    def run(self):
        try:
            print("Worker started")
            
            # Select strategy
            if self.use_direct:
                strategy = DirectReplacementStrategy(self.gtaiv_path)
                print("Using Direct Replacement Strategy")
            else:
                strategy = FusionFixReplacementStrategy(self.gtaiv_path)
                print("Using FusionFix Replacement Strategy")

            rpf_path = strategy.get_rpf_path(self.selected_radio)
            dat15_path = strategy.get_dat15_path()
            os.makedirs(os.path.dirname(dat15_path), exist_ok=True)
            lock = QLockFile(dat15_path + ".lock")
            lock.setStaleLockTime(0)
            if not lock.tryLock(0):
                raise RuntimeError("Another replacement is already updating this game's radio files.")
            try:
                strategy.prepare_rpf(self.selected_radio)
                strategy.prepare_dat15()
                success = self.replace(rpf_path, dat15_path)
            finally:
                lock.unlock()
            if success:
                self.progress.emit(100)
                self.completed.emit()
            else:
                self.cancelled.emit()
        except Exception as e:
            print(f"Worker encountered an error: {e}")
            self.error.emit(str(e))

    def replace(self, rpf_path, dat15_path):
        radio = self.selected_radio[:-4].upper()
        target = f"{radio}/{self.selected_song}"
        parser = RadioParser(rpf_path, os.path.join(self.gtaiv_path, "GTAIV.exe"))
        check_archive_layout(parser)

        with tempfile.TemporaryDirectory(dir=os.path.dirname(rpf_path)) as work, \
                tempfile.TemporaryDirectory(dir=os.path.dirname(dat15_path)) as config:
            parser.extract_file(target, work)
            extracted = os.path.join(work, self.selected_song)
            self.progress.emit(25)
            if self.isInterruptionRequested():
                return False
            duration = replace_special_audio(extracted, self.new_song_path, parser.known_filenames)
            self.progress.emit(50)
            if self.isInterruptionRequested():
                return False

            staged_rpf = os.path.join(work, self.selected_radio)
            shutil.copy2(rpf_path, staged_rpf)
            replace_archive_entry(staged_rpf, parser, target, extracted)
            staged_dat = os.path.join(config, "sounds.dat15")
            shutil.copy2(dat15_path, staged_dat)
            update_song_duration(self.gtaiv_path, radio, self.selected_song, duration, dat15_path=staged_dat)
            self.progress.emit(75)
            if self.isInterruptionRequested():
                return False

            # Both conversions have succeeded. Keep the previous config for
            # rollback if the game has locked the station archive.
            with open(extracted, "rb") as audio:
                digest = hashlib.sha256(audio.read()).hexdigest()
            backup = dat15_path + "_backup"
            os.replace(staged_dat + "_backup", backup)
            os.replace(staged_dat, dat15_path)
            try:
                os.replace(staged_rpf, rpf_path)
            except OSError:
                shutil.copy2(backup, staged_dat)
                os.replace(staged_dat, dat15_path)
                raise
            record_replacement(rpf_path, self.selected_song, self.new_song_path, digest)
            return True


class GTAIVEditor(QMainWindow):
    def __init__(self):
        super().__init__()
        self.gtaiv_path = ""
        self.use_direct = False
        self.selected_radio = ""
        self.selected_song = ""
        self.new_song_path = ""
        self.worker = None

        self.song_select_page = None
        self.radio_select_page = None
        self.intro_page = IntroPage(on_next=self.goto_radio_select)
        self.replace_page = None
        self.progress_page = ProgressPage(on_cancel=self.cancel_replace)

        self.setWindowTitle("GTA IV Radio Editor")
        self.setMinimumSize(800, 600)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.init_ui()

    def init_ui(self):
        self.stack.addWidget(self.intro_page)
        self.stack.addWidget(self.progress_page)
        self.stack.setCurrentWidget(self.intro_page)

    def start_replace(self, new_song_path):
        self.new_song_path = new_song_path

        if not check_ffmpeg():
            if not install_ffmpeg(self):
                QMessageBox.critical(
                    self,
                    "Error",
                    "FFmpeg is required for audio processing. The operation cannot continue without it.",
                    QMessageBox.Ok
                )
                return

        self.worker = ReplaceSongWorker(
            self.gtaiv_path, self.selected_radio, self.selected_song, self.new_song_path, self.use_direct
        )

        self.worker.progress.connect(self.update_progress)
        self.worker.completed.connect(self.on_replace_finished)
        self.worker.cancelled.connect(self.on_replace_cancelled)
        self.worker.error.connect(self.on_replace_error)

        self.progress_page.update_progress(0)
        self.worker.start()
        self.stack.setCurrentWidget(self.progress_page)

    def goto_radio_select(self, gtaiv_path, use_direct=False):
        self.gtaiv_path = gtaiv_path
        self.use_direct = use_direct
        strategy = DirectReplacementStrategy if use_direct else FusionFixReplacementStrategy
        self.strategy = strategy(gtaiv_path)
        self.changes = StationChanges(self.strategy, use_direct)
        if self.radio_select_page is not None:
            self.radio_select_page.deleteLater()
        self.radio_select_page = RadioSelectPage(
            changes=self.changes,
            gtaiv_path=self.gtaiv_path,
            on_next=self.goto_song_select,
            on_back=self.goto_intro
        )
        self.stack.addWidget(self.radio_select_page)
        self.stack.setCurrentWidget(self.radio_select_page)

    def goto_intro(self):
        self.stack.setCurrentWidget(self.intro_page)

    def goto_song_select(self, selected_radio):
        self.selected_radio = selected_radio
        self.changes.refresh(selected_radio)
        if self.song_select_page is not None:
            self.song_select_page.deleteLater()
        self.song_select_page = SongSelectPage(
            paths=self.strategy.browse_paths(selected_radio),
            changes=self.changes,
            gtaiv_path=self.gtaiv_path,
            selected_radio=self.selected_radio,
            on_next=self.goto_replace,
            on_back=self.goto_radio_select_back
        )
        self.stack.addWidget(self.song_select_page)
        self.stack.setCurrentWidget(self.song_select_page)

    def goto_radio_select_back(self):
        self.changes.refresh(self.selected_radio)
        self.stack.setCurrentWidget(self.radio_select_page)

    def goto_replace(self, selected_song):
        self.selected_song = selected_song
        if self.replace_page is not None:
            self.replace_page.deleteLater()
        self.replace_page = ReplacePage(
            selected_song=self.selected_song,
            on_replace=self.start_replace,
            on_back=self.goto_song_select_back
        )
        self.stack.addWidget(self.replace_page)
        self.stack.setCurrentWidget(self.replace_page)

    def goto_song_select_back(self):
        self.stack.setCurrentWidget(self.song_select_page)

    def update_progress(self, value):
        self.progress_page.update_progress(value)

    def on_replace_finished(self):
        self.progress_page.update_progress(100)
        self.goto_radio_select_back()
        QMessageBox.information(self, "Success", "The song was successfully replaced!")

    def on_replace_error(self, message):
        QMessageBox.critical(self, "Error", f"An error occurred: {message}", QMessageBox.StandardButton.Ok,
                             QMessageBox.StandardButton.NoButton)
        self.stack.setCurrentWidget(self.replace_page)

    def cancel_replace(self):
        if self.worker is not None:
            self.worker.requestInterruption()

    def on_replace_cancelled(self):
        QMessageBox.information(self, "Cancelled", "The replacement operation has been cancelled.")
        self.stack.setCurrentWidget(self.intro_page)
