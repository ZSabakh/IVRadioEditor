"""Preserve GTA IV stream routing and DJ events across an IVAudioConv encode."""

import os
import struct
import shutil
from typing import NamedTuple
from dataclasses import dataclass


# A streamed IVAUD indexes its per-channel headers by hash. The encoder hashes
# even literal "hash:123" OAF names, and can omit words from unsigned DJ events.
STREAM_HEADER = struct.Struct("<QIIIQQIII")
CHANNEL_ENTRY = struct.Struct("<QII")
EVENT = struct.Struct("<IIII")
REGION_EVENT = 148611320
OUTRO_START = 2110693280
OUTRO_END = 1910037677


class Channel(NamedTuple):
    name_hash: int
    directory_hash_offset: int
    header_hash_offset: int


@dataclass
class StreamMetadata:
    channels: list[Channel]
    audio_start: int
    event_groups: int
    events_offset: int
    events: bytes

    @classmethod
    def read(cls, stream):
        size = os.fstat(stream.fileno()).st_size
        header = stream.read(STREAM_HEADER.size)
        if len(header) != STREAM_HEADER.size:
            raise ValueError("Incomplete radio audio header.")
        end, _, _, _, directory, events, count, groups, audio_start = STREAM_HEADER.unpack(header)
        data = directory + count * CHANNEL_ENTRY.size
        if not (count in (1, 2) and STREAM_HEADER.size <= directory < data <= events <= end <= audio_start <= size):
            raise ValueError("The selected entry is damaged or is not a mono or stereo radio stream.")

        channels = []
        for index in range(count):
            entry = directory + index * CHANNEL_ENTRY.size
            stream.seek(entry)
            relative, channel_id, length = CHANNEL_ENTRY.unpack(stream.read(CHANNEL_ENTRY.size))
            channel = data + relative + 8  # hash follows the channel's 64-bit link
            if length < 12 or data + relative + length > events:
                raise ValueError("Invalid radio channel length.")
            stream.seek(channel)
            if stream.read(4) != struct.pack("<I", channel_id):
                raise ValueError("Invalid radio channel header.")
            channels.append(Channel(channel_id, entry + 8, channel))
        stream.seek(events)
        return cls(channels, audio_start, groups, events, stream.read(end - events))

    def retimed_events(self, duration_ms):
        events = bytearray(self.events)
        data = self.event_groups * CHANNEL_ENTRY.size
        if data > len(events):
            raise ValueError("Incomplete radio timestamp directory.")
        # Groups have the same directory layout as channels. The group owner
        # and every event's type, parameter and flags come from the game.
        for group in range(self.event_groups):
            relative, _, length = CHANNEL_ENTRY.unpack_from(events, group * CHANNEL_ENTRY.size)
            start = data + relative
            stop = start + length
            if length < 8 or stop > len(events) or (length - 8) % EVENT.size:
                raise ValueError("Invalid radio timestamp group.")
            if struct.unpack_from("<I", events, start + 4)[0] != length - 8:
                raise ValueError("Invalid radio timestamp payload.")
            for pos in range(start + 8, stop, EVENT.size):
                kind, parameter, _, time = EVENT.unpack_from(events, pos)
                if kind == REGION_EVENT:
                    if parameter == OUTRO_START:
                        time = max(0, duration_ms - 7000)
                    elif parameter == OUTRO_END:
                        time = max(0, duration_ms - 1000)
                    else:
                        time = min(time, duration_ms)
                    struct.pack_into("<I", events, pos + 12, time)
        return events

    def apply(self, packed_path, duration_ms):
        events = self.retimed_events(duration_ms)
        restored = f"{packed_path}.restored"
        with open(packed_path, "rb") as stream, open(restored, "wb") as output:
            packed = StreamMetadata.read(stream)
            if len(packed.channels) != len(self.channels):
                raise ValueError("IVAudioConv changed the channel count.")
            stream.seek(0)
            header = bytearray(stream.read(packed.audio_start))
            for source, dest in zip(self.channels, packed.channels):
                for offset in (dest.directory_hash_offset, dest.header_hash_offset):
                    struct.pack_into("<I", header, offset, source.name_hash)

            # IVAudioConv can drop entire event groups. Keep the new audio's
            # seek table after the restored events and align its first block.
            start = packed.events_offset
            header[start:start + len(packed.events)] = events
            header.extend(bytes(-len(header) % 2048))
            struct.pack_into("<Q", header, 0, start + len(events))
            struct.pack_into("<II", header, 40, self.event_groups, len(header))
            output.write(header)
            shutil.copyfileobj(stream, output)
        os.replace(restored, packed_path)
