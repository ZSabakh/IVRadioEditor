"""Identify committed replacements and pre-existing FusionFix overrides."""
from contextlib import nullcontext
import hashlib
import os
from pathlib import Path

from PySide6.QtCore import QObject, QSettings, QThreadPool, Signal

from radio_archive import RadioParser, song_entries


def _history(archive):
    settings = QSettings("IVRadioEditor", "Replacements")
    path = os.path.normcase(os.path.realpath(archive))
    settings.beginGroup(hashlib.sha256(os.fsencode(path)).hexdigest())
    return settings


def record_replacement(archive, song, source, digest):
    settings = _history(archive)
    settings.setValue(song, [digest, Path(source).stem])
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        print("Could not save replacement history.")


def _entry_digest(stream, entry):
    stream.seek(entry["offset"])
    remaining = entry["size"]
    digest = hashlib.sha256()
    while remaining:
        chunk = stream.read(min(remaining, 1024 * 1024))
        if not chunk:
            raise ValueError("Incomplete radio archive entry.")
        digest.update(chunk)
        remaining -= len(chunk)
    return digest.hexdigest()


def _inspect(archive, base, exe, history):
    current = song_entries(RadioParser(archive, exe))
    originals = song_entries(RadioParser(base, exe)) if base else {}
    labels = {}
    baseline = open(base, "rb") if base else nullcontext()
    with baseline as original, open(archive, "rb") as stream:
        for song, entry in current.items():
            known = history.get(song)
            digest = None
            if isinstance(known, list) and len(known) == 2:
                digest = _entry_digest(stream, entry)
                if digest == known[0]:
                    labels[song] = f"Replaced · {known[1]}"
                    continue
            if original:
                other = originals.get(song)
                if (not other or entry["size"] != other["size"]
                        or (digest or _entry_digest(stream, entry)) != _entry_digest(original, other)):
                    labels[song] = "Modified"
    return labels


class StationChanges(QObject):
    updated = Signal(str, dict)
    scanned = Signal(str, object, dict, str)

    def __init__(self, strategy, use_direct):
        super().__init__()
        self.strategy = strategy
        self.use_direct = use_direct
        self.versions = {}
        self.labels = {}
        self.scanned.connect(self._receive)

    def refresh(self, radio):
        archive = self.strategy.get_rpf_path(radio)
        root = self.strategy.gtaiv_path
        base = None if self.use_direct else os.path.join(root, "pc", "audio", "sfx", radio)
        settings = _history(archive)
        history = {song: settings.value(song) for song in settings.childKeys()}
        try:
            version = []
            if os.path.isfile(archive) and (base or history):
                for path in filter(None, (archive, base)):
                    stat = os.stat(path)
                    version.append((stat.st_ino, stat.st_mtime_ns, stat.st_size))
        except OSError as exc:
            print(f"Could not inspect {radio}: {exc}")
            version = []
        if self.versions.get(radio) == version:
            return
        self.versions[radio] = version
        self.labels[radio] = {}
        self.updated.emit(radio, {})
        if version:
            def scan():
                try:
                    labels = _inspect(archive, base, os.path.join(root, "GTAIV.exe"), history)
                except Exception as exc:
                    self.scanned.emit(radio, version, {}, str(exc))
                else:
                    self.scanned.emit(radio, version, labels, "")
            QThreadPool.globalInstance().start(scan)

    def _receive(self, radio, version, labels, error):
        if self.versions.get(radio) != version:
            return
        if error:
            print(f"Could not inspect {radio}: {error}")
            self.versions.pop(radio)
        self.labels[radio] = labels
        self.updated.emit(radio, labels)
