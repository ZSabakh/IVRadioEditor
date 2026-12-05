import os

from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton, QHBoxLayout, \
    QMessageBox, QStyle
from PySide6.QtCore import Qt, QObject, Signal, QSize, QThreadPool
from ui.styles import BUTTON_STYLE, SONG_LIST_STYLE
from radio_archive import RadioParser, song_entries
from ui.preview_player import PreviewPlayer
from audio_utils import browse_durations

class SongItemWidget(QWidget):
    preview_clicked = Signal(str)

    def __init__(self, song_name, duration_text, item, list_widget, parent=None):
        super().__init__(parent)
        self.song_name = song_name
        self.item = item
        self.list_widget = list_widget
        
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        
        self.label = QLabel(song_name)
        self.label.setStyleSheet("color: white; font-size: 14px; font-weight: bold;")
        
        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: #FFC107;")
        self.dur_label = QLabel(duration_text)
        self.dur_label.setStyleSheet("color: #B0BEC5; font-size: 12px;")
        
        self.play_btn = QPushButton()
        self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.play_btn.setFixedSize(30, 30)
        self.play_btn.setStyleSheet("background-color: transparent; border: none;")
        self.play_btn.clicked.connect(self.on_click)
        
        self.loading_label = QLabel("Loading...")
        self.loading_label.setStyleSheet("color: #FFC107; font-size: 10px;")
        self.loading_label.hide()
        
        layout.addWidget(self.label)
        layout.addStretch()
        layout.addWidget(self.status_label)
        layout.addWidget(self.dur_label)
        layout.addSpacing(15)
        layout.addWidget(self.loading_label)
        layout.addWidget(self.play_btn)
        
    def on_click(self):
        self.preview_clicked.emit(self.song_name)

    def mousePressEvent(self, event):
        self.list_widget.setCurrentItem(self.item)
        super().mousePressEvent(event)
        
    def set_playing(self, playing):
        self.loading_label.hide()
        self.play_btn.show()
        if playing:
            self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPause))
        else:
            self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))

    def set_paused(self, paused):
        if paused:
            self.play_btn.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
            
    def set_loading(self, loading):
        if loading:
            self.play_btn.hide()
            self.loading_label.show()
        else:
            self.loading_label.hide()
            self.play_btn.show()


class DurationResult(QObject):
    loaded = Signal(dict)


class SongSelectPage(QWidget):

    def __init__(self, gtaiv_path, selected_radio, on_next, on_back, paths, changes):
        super().__init__()
        self.gtaiv_path = gtaiv_path
        self.selected_radio = selected_radio
        self.on_next = on_next
        self.on_back = on_back
        
        self.player = PreviewPlayer(self)
        self.player.playback_started.connect(self.on_playback_started)
        self.player.playback_paused.connect(self.on_playback_paused)
        self.player.playback_stopped.connect(self.on_playback_stopped)
        self.player.extraction_started.connect(self.on_extraction_started)
        self.player.error_occurred.connect(self.on_preview_error)
        
        self.durations = {}
        self.song_widgets = {}
        self.current_preview_song = None
        self.parser = None

        self.layout = QVBoxLayout(self)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        title = QLabel("Select a Song to Replace", self)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 24px; font-weight: bold; color: #FFC107;")
        self.layout.addWidget(title)

        self.song_list = QListWidget(self)
        self.song_list.setStyleSheet(SONG_LIST_STYLE)
        self.layout.addWidget(self.song_list)

        buttons_layout = QHBoxLayout()

        self.back_button = QPushButton("Back", self)
        self.back_button.clicked.connect(self.on_back)
        self.back_button.setStyleSheet(BUTTON_STYLE)
        buttons_layout.addWidget(self.back_button)

        self.next_button = QPushButton("Next", self)
        self.next_button.clicked.connect(self.proceed)
        self.next_button.setStyleSheet(BUTTON_STYLE)
        buttons_layout.addWidget(self.next_button)

        self.layout.addLayout(buttons_layout)

        archive, config = paths
        self.load_songs(archive)
        self.show_changes(selected_radio, changes.labels.get(selected_radio, {}))
        changes.updated.connect(self.show_changes)
        result = DurationResult()
        result.loaded.connect(self.show_durations)
        QThreadPool.globalInstance().start(lambda: result.loaded.emit(browse_durations(config)))

    def hideEvent(self, event):
        self.player.stop_playback()
        super().hideEvent(event)

    def show_changes(self, radio, labels):
        if radio == self.selected_radio:
            for song, widget in self.song_widgets.items():
                widget.status_label.setText(labels.get(song, ""))

    def show_durations(self, durations):
        self.durations = durations
        for song, widget in self.song_widgets.items():
            widget.dur_label.setText(self.format_duration(self.duration(song)))

    def duration(self, song):
        return self.durations.get(f"{self.selected_radio[:-4].upper()}_{song.upper()}", 0)

    def load_songs(self, archive):
        self.parser = RadioParser(archive, os.path.join(self.gtaiv_path, "GTAIV.exe"))
        songs = sorted(song_entries(self.parser))
        if not songs:
            QMessageBox.warning(self, "No Songs Found", "No songs found in the selected radio.",
                                QMessageBox.StandardButton.Ok,
                                QMessageBox.StandardButton.NoButton)
            return

        for song in songs:
            item = QListWidgetItem(self.song_list)
            item.setSizeHint(QSize(0, 50)) 
            
            widget = SongItemWidget(song, "--:--", item, self.song_list)
            widget.preview_clicked.connect(self.play_preview)
            
            self.song_list.setItemWidget(item, widget)
            self.song_widgets[song] = widget
            
            item.setData(Qt.UserRole, song)

    def format_duration(self, ms):
        if ms <= 0:
            return "--:--"
        seconds = (ms // 1000) % 60
        minutes = (ms // 60000)
        return f"{minutes}:{seconds:02}"

    def play_preview(self, song_name):
        duration = self.duration(song_name)
        
        self.current_preview_song = song_name
        self.player.preview_song(self.selected_radio, song_name, duration, self.parser)

    def on_playback_started(self, song_name):
        if song_name in self.song_widgets:
            self.song_widgets[song_name].set_loading(False)
            self.song_widgets[song_name].set_playing(True)

    def on_playback_paused(self, song_name):
        if song_name in self.song_widgets:
            self.song_widgets[song_name].set_paused(True)

    def on_playback_stopped(self, song_name):
        if song_name in self.song_widgets:
            self.song_widgets[song_name].set_loading(False)
            self.song_widgets[song_name].set_playing(False)
        
        if self.current_preview_song == song_name:
            self.current_preview_song = None

    def on_extraction_started(self, song_name):
        if song_name in self.song_widgets:
            self.song_widgets[song_name].set_loading(True)

    def on_preview_error(self, msg):
        QMessageBox.warning(self, "Preview Error", f"Failed to play preview: {msg}")

    def proceed(self):
        self.player.stop_playback()
        
        selected_item = self.song_list.currentItem()
        if not selected_item:
            QMessageBox.warning(self, "No Song Selected", "Please select a song to replace.",
                                QMessageBox.StandardButton.Ok,
                                QMessageBox.StandardButton.NoButton)
            return

        self.on_next(selected_item.data(Qt.UserRole))
