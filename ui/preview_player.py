import os
import subprocess
import tempfile
from PySide6.QtCore import QObject, QTimer, QUrl, Signal, QThreadPool, Slot
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from audio_utils import get_ivaudioconv_path

class AudioExtractor(QObject):
    finished = Signal(str) 
    error = Signal(str)

    def __init__(self, selected_radio, selected_song, output_dir, parser):
        super().__init__()
        self.selected_radio = selected_radio
        self.selected_song = selected_song
        self.output_dir = output_dir
        self.parser = parser

    def run(self):
        try:
            cache_filename = f"{self.selected_radio}_{self.selected_song}.wav"
            final_wav = os.path.join(self.output_dir.name, cache_filename)
            
            if os.path.exists(final_wav):
                self.finished.emit(final_wav)
                return

            radio_name = self.selected_radio[:-4].upper()
            full_song_path = f"{radio_name}/{self.selected_song}"
            
            with tempfile.TemporaryDirectory(dir=self.output_dir.name) as work:
                self.parser.extract_file(full_song_path, work)
                subprocess.run([get_ivaudioconv_path(), self.selected_song], cwd=work,
                               check=True, capture_output=True)
                if not os.path.isfile(final_wav):
                    os.replace(os.path.join(work, self.selected_song + ".wav"), final_wav)

            self.finished.emit(final_wav)
            
        except Exception as e:
            self.error.emit(str(e))

class PreviewPlayer(QObject):
    playback_started = Signal(str) # song_key
    playback_paused = Signal(str) # song_key
    playback_stopped = Signal(str) # song_key
    extraction_started = Signal(str) # song_key
    error_occurred = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)
        
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.stop_playback)
        
        self.player.mediaStatusChanged.connect(self.on_media_status_changed)
        self.current_extractor = None
        
        self.temp_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        
        self.current_song_key = None
        self.remaining_ms = 0

    def preview_song(self, selected_radio, selected_song, duration_ms, parser):
        key = selected_song 
        
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState and self.current_song_key == key:
            self.pause_playback()
            return
        elif self.player.playbackState() == QMediaPlayer.PlaybackState.PausedState and self.current_song_key == key:
            self.resume_playback()
            return
            
        self.stop_playback()
        self.current_song_key = key
        self.remaining_ms = duration_ms
        
        self.extraction_started.emit(key)
        
        self.current_extractor = AudioExtractor(selected_radio, selected_song, self.temp_dir, parser)
        self.current_extractor.finished.connect(self.start_playback)
        self.current_extractor.error.connect(self.on_error)
        QThreadPool.globalInstance().start(self.current_extractor.run)

    @Slot(str)
    def start_playback(self, wav_path):
        if self.current_extractor is None or self.sender() != self.current_extractor:
            return
        duration_ms = self.remaining_ms
        self.player.setSource(QUrl.fromLocalFile(wav_path))
        self.audio_output.setVolume(1.0)
        self.player.play()
        if self.current_song_key:
            self.playback_started.emit(self.current_song_key)
        
        if duration_ms > 0:
            self.timer.start(duration_ms)

    def pause_playback(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.remaining_ms = self.timer.remainingTime()
            self.timer.stop()
            self.player.pause()
            if self.current_song_key:
                self.playback_paused.emit(self.current_song_key)

    def resume_playback(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PausedState:
            self.player.play()
            if self.remaining_ms > 0:
                self.timer.start(self.remaining_ms)
            if self.current_song_key:
                self.playback_started.emit(self.current_song_key)

    def stop_playback(self):
        old_key = self.current_song_key
        self.player.stop()
        self.timer.stop()
        self.current_song_key = None
        self.current_extractor = None
        if old_key:
            self.playback_stopped.emit(old_key)

    def on_media_status_changed(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.stop_playback()

    @Slot(str)
    def on_error(self, msg):
        if self.current_extractor is None or self.sender() != self.current_extractor:
            return
        self.error_occurred.emit(msg)
        self.stop_playback()
