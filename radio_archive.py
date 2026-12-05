"""Replace a radio entry in a staged RPF3 archive."""

import os
from functools import lru_cache
from importlib.resources import files
import shutil
import struct

from pyrpfiv import RPFParser
from Crypto.Cipher import AES
from pyrpfiv.constants import ENTRY_SIZE, TOC_START_OFFSET
from pyrpfiv.crypto import decrypt_toc


@lru_cache(maxsize=1)
def _channel_names():
    names = {}
    with files("pyrpfiv").joinpath("hashes.ini").open(encoding="utf-8") as source:
        for line in source:
            key, separator, name = line.strip().partition("=")
            if separator:
                try:
                    names[int(key)] = name
                except ValueError:
                    continue
    return names


class RadioParser(RPFParser):
    def init_known_filenames(self):
        self.known_filenames = _channel_names()


def song_entries(parser):
    return {entry["path"].rsplit("/", 1)[-1]: entry for entry in parser.paths
            if not entry["path"].rsplit("/", 1)[-1].startswith(("ID_", "SOLO_"))}


def check_archive_layout(parser):
    files = sorted(parser.paths, key=lambda entry: entry["offset"])
    end = os.path.getsize(parser.rpf_filename)
    for entry in reversed(files):
        if entry["offset"] + entry["size"] > end:
            raise ValueError(
                f"{entry['path']} overlaps another entry or extends past the archive. "
                f"Restore {os.path.basename(parser.rpf_filename)} from a clean copy "
                "and reapply the station's replacements."
            )
        end = entry["offset"]


def replace_archive_entry(archive, parser, target, source):
    """Keep the original offset when the payload fits, otherwise append it."""
    entry = next(item for item in parser.paths if item["path"] == target)
    toc_entry = next(item for item in parser.entries
                     if item["type"] == "file" and item["offset"] == entry["offset"]
                     and item["name"] == target.rsplit("/", 1)[-1])
    size = os.path.getsize(source)
    offset = entry["offset"]
    archive_size = os.path.getsize(archive)
    next_offset = min((item["offset"] for item in parser.paths if item["offset"] > offset),
                      default=None)
    if next_offset is not None and offset + size > next_offset:
        offset = (archive_size + 2047) & ~2047
    if offset + size > 0x80000000:
        raise ValueError("The replacement exceeds the RPF3 archive size limit.")

    with open(archive, "r+b") as output, open(source, "rb") as audio:
        version, toc_size, count, _, encrypted = struct.unpack("<4sIIII", output.read(20))
        index = toc_entry["index"]
        if version != b"RPF3" or index >= count or count * ENTRY_SIZE > toc_size:
            raise ValueError("Invalid radio archive table of contents.")
        # Each 16-byte RPF3 directory entry is an independent ECB block.
        position = TOC_START_OFFSET + index * ENTRY_SIZE
        output.seek(position)
        record = output.read(ENTRY_SIZE)
        if encrypted:
            record = decrypt_toc(record, parser.aes_key)
        name, old_size, old_offset, flags = struct.unpack("<IIII", record)
        if (name, old_size, old_offset) != (toc_entry["name_hash"], entry["size"], entry["offset"]):
            raise ValueError("The radio archive changed during replacement.")
        record = struct.pack("<IIII", name, size, offset, flags)
        if encrypted:
            cipher = AES.new(parser.aes_key, AES.MODE_ECB)
            for _ in range(16):
                record = cipher.encrypt(record)
        output.seek(offset)
        shutil.copyfileobj(audio, output)
        output.seek(position)
        output.write(record)
