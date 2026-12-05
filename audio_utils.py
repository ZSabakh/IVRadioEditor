import os
from functools import lru_cache
import subprocess
import json
import tempfile
import shutil
import wave
from radio_stream import StreamMetadata
from pydub import AudioSegment
from utils import resource_path, check_ffmpeg

def get_ivam_path():
    """Returns absolute path to ivam.exe and verifies existence."""
    path = os.path.abspath(resource_path("tools/ivam.exe"))
    if not os.path.exists(path):
        raise FileNotFoundError(f"ivam.exe not found at {path}")
    return path

def get_ivaudioconv_path():
    """Returns absolute path to IVAudioConv.exe and verifies existence."""
    path = os.path.abspath(resource_path("tools/IVAudioConv.exe"))
    if not os.path.exists(path):
        raise FileNotFoundError(f"IVAudioConv.exe not found at {path}")
    return path

def convert_dat15_to_json(dat15_path, output_dir):
    """Converts sounds.dat15 to JSON in output_dir."""
    ivam_path = get_ivam_path()
    
    temp_dat15 = os.path.join(output_dir, "sounds.dat15")
    shutil.copy2(dat15_path, temp_dat15)
    
    # Run ivam
    subprocess.run([ivam_path, "sounds.dat15"], cwd=output_dir, check=True, capture_output=True)
    
    json_path = os.path.join(output_dir, "sounds.dat15.json")
    if not os.path.exists(json_path):
        raise FileNotFoundError("sounds.dat15.json not generated")
    return json_path

def convert_json_to_dat15(json_path, output_dat15_path):
    """Converts sounds.dat15.json back to sounds.dat15."""
    ivam_path = get_ivam_path()
    work_dir = os.path.dirname(json_path)
    
    subprocess.run([ivam_path, "gen"], cwd=work_dir, check=True, capture_output=True)
    
    gen_file = os.path.join(work_dir, "sounds.dat15.gen")
    if not os.path.exists(gen_file):
        raise FileNotFoundError("sounds.dat15.gen not generated")
        
    if os.path.exists(output_dat15_path):
        os.remove(output_dat15_path)
    shutil.move(gen_file, output_dat15_path)

def get_sounds_dat15_data(gtaiv_dir, dat15_path=None):
    """Parses sounds.dat15 and returns the JSON data."""
    if dat15_path:
        dat15_file = dat15_path
    else:
        dat15_file = os.path.join(gtaiv_dir, "pc", "audio", "config", "sounds.dat15")
    
    if not os.path.exists(dat15_file):
        return {}
        
    with tempfile.TemporaryDirectory() as temp_dir:
        try:
            json_path = convert_dat15_to_json(dat15_file, temp_dir)
            with open(json_path, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"Error parsing dat15: {e}")
            return {}

def browse_durations(path):
    try:
        stat = os.stat(path)
        return _read_durations(path, stat.st_mtime_ns, stat.st_size, stat.st_ino)
    except (OSError, ValueError) as exc:
        print(f"Could not load radio durations: {exc}")
        return {}


@lru_cache(maxsize=2)
def _read_durations(path, modified, size, inode):
    data = get_sounds_dat15_data(None, path)
    if not data:
        raise ValueError(f"No metadata in {path}")
    return {name: item["Metadata"]["__field00"] for name, item in data.items()
            if name.startswith("RADIO_") and isinstance(item, dict) and "__field00" in item.get("Metadata", {})}


def update_song_duration(gtaiv_dir, radio, song, new_length, dat15_path=None):
    """Updates song duration in sounds.dat15."""
    if dat15_path:
        dat15_file = dat15_path
    else:
        dat15_file = os.path.join(gtaiv_dir, "pc", "audio", "config", "sounds.dat15")
        
    if not os.path.exists(dat15_file):
        raise FileNotFoundError(f"{dat15_file} not found")
        
    with tempfile.TemporaryDirectory() as temp_dir:
        json_path = convert_dat15_to_json(dat15_file, temp_dir)
        
        with open(json_path, "r") as f:
            data = json.load(f)
            
        entry_name = f"{radio.upper()}_{song.upper()}"
        if entry_name in data:
            data[entry_name]["Metadata"]["__field00"] = new_length
            print(f"Updated {entry_name} duration to {new_length}")
        else:
            print(f"Warning: {entry_name} not found in metadata")
            
        with open(json_path, "w") as f:
            json.dump(data, f, indent=4)
            
        # Create backup
        backup_file = f"{dat15_file}_backup"
        if os.path.exists(backup_file):
             os.remove(backup_file)
        if os.path.exists(dat15_file):
             shutil.copy2(dat15_file, backup_file)
             
        convert_json_to_dat15(json_path, dat15_file)
        
        if entry_name in data:
            check_data = get_sounds_dat15_data(None, dat15_file)
            if get_song_duration(check_data, radio, song) != new_length:
                raise ValueError(f"Could not verify the new duration for {entry_name}.")


def get_song_duration(data, radio, song):
    entry_name = f"{radio.upper()}_{song.upper()}"
    if entry_name in data:
        return data[entry_name].get("Metadata", {}).get("__field00", 0)
    return 0

def process_audio(track_name, new_audio_file, sample_rate, channels, swap_stereo):
    """Write PCM in the channel order and sample rate of the target stream."""
    if not check_ffmpeg():
        raise RuntimeError("FFmpeg is required for audio processing.")

    audio = AudioSegment.from_file(new_audio_file)
    gain_db = -8.0 - audio.dBFS if audio.rms else 0.0
    duration_ms = int(audio.duration_seconds * 1000)
    print(f"Audio RMS: {audio.dBFS:.2f} dBFS. Applying gain: {gain_db:.2f} dB")
    del audio

    filters = []
    if channels == 2:
        filters.append("aformat=channel_layouts=stereo")
        if swap_stereo:
            filters.append("pan=stereo|c0=c1|c1=c0")
    filters.extend([
        "highpass=f=30", f"volume={gain_db:.2f}dB", "apad=pad_dur=2",
        "alimiter=limit=0.94:attack=5:release=50",
    ])
    cmd = [
        "ffmpeg", "-y", "-i", new_audio_file, "-map", "0:a:0", "-map_metadata", "-1",
        "-af", ",".join(filters), "-ar", str(sample_rate), "-ac", str(channels),
        "-c:a", "pcm_s16le", f"{track_name}.wav",
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(exc.stderr.decode(errors="replace")) from exc
    return duration_ms


def replace_special_audio(original_audio, new_audio_file, channel_names):
    """Encode the replacement and return its unpadded playback duration in ms."""
    with open(original_audio, "rb") as stream:
        metadata = StreamMetadata.read(stream)

    converter = get_ivaudioconv_path()
    work = os.path.dirname(os.path.abspath(original_audio))
    track = os.path.basename(original_audio)
    subprocess.run([converter, track], cwd=work, check=True)
    wav_file = f"{original_audio}.wav"
    with wave.open(wav_file, "rb") as wav:
        sample_rate = wav.getframerate()
        channels = wav.getnchannels()
    if channels != len(metadata.channels):
        raise ValueError("Extracted WAV and stream channel counts differ.")

    first_id = metadata.channels[0].name_hash
    swap_stereo = channel_names.get(first_id, "").upper().endswith("_RIGHT")
    duration = process_audio(original_audio, new_audio_file, sample_rate, channels, swap_stereo)
    with wave.open(wav_file, "rb") as wav:
        padded_duration = round(1000 * wav.getnframes() / wav.getframerate())

    os.remove(original_audio)
    subprocess.run([converter, f"{track}.oaf", f"{track}.wav"], cwd=work, check=True)
    metadata.apply(original_audio, padded_duration)
    return duration
