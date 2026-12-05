# IV Radio Editor

A desktop application that allows you to customize the radio experience in Grand Theft Auto IV by replacing songs while maintaining the game's audio format and integrity.

<div style="display: flex; justify-content: space-between; margin: 20px 0;">
    <img src="assets/image.png" alt="Radio station selection interface showing a grid of GTA IV radio station logos with their names" width="400"/>
    <img src="assets/image-1.png" alt="Song replacement interface displaying a list of songs from the selected radio station with options to choose a replacement track" width="400"/>
</div>

## ⚠️ Important Notes

- **Game Version Compatibility**:
  - This tool is compatible with GTA IV executable version 1.0.4.0, 1.0.4r2, 1.0.6.0, 1.0.7.0, 1.0.8.0, 1.2.0.32, 1.2.0.43, or 1.2.0.59 (other versions are not supported). If you own a legitimate copy of another version, you may temporarily use a backup of the working version's executable in your game directory for compatibility purposes. Users must own a legitimate copy of the game to use this tool.
  - Not tested with Episodes from Liberty City (EFLC) - likely won't work
- **File Modifications**: This tool offers two replacement methods:
  - **FusionFix (Recommended)**: Safely modifies files in the `update` folder, leaving original game files untouched.
  - **Direct Replacement**: Directly modifies game files (Risky - backups recommended).
- **Dependencies**: FusionFix is required for the recommended replacement method.
- **Disclaimer**: The creator is not responsible for any issues that may arise from the use of this application

## Features

- **User-friendly Interface**: Modern, dark-themed GUI built with PySide6
- **Safe Modding**: Supports FusionFix's `update` folder mechanism to prevent overwriting original game files
- **Step-by-step Workflow**: Guided process for replacing songs
- **Radio Station Support**: Aims to be compatible with all GTA IV radio stations
- **Audio Processing**: Automatically handles audio format conversion
- **Metadata Updates**: Updates song length and metadata in game files
- **Replacement Indicators**: Shows replaced songs and station counts.

## Dependencies

- PySide6: Modern Qt-based GUI framework
- pydub: Audio processing library
- pyrpfiv: RPF file format parser for GTA IV (Published on [PyPI](https://pypi.org/project/pyrpfiv/))
- qt_material: Material design styling

## Project Structure

```
├── app.py                   # Main application entry point
├── audio_utils.py           # Audio conversion and song duration updates
├── radio_archive.py         # RPF archive parsing and track replacement
├── radio_stream.py          # Channel routing and DJ timestamps
├── replacement_strategy.py  # FusionFix and Direct Replacement file paths
├── station_changes.py       # Replacement history and modification detection
├── utils.py                 # Resource paths and FFmpeg setup
├── ui/                      # User interface components
│   ├── main_window.py       # Main window and replacement workflow
│   ├── pages/               # Individual screens
│   │   ├── intro.py         # Game directory and replacement method
│   │   ├── radio_select.py  # Radio station selection
│   │   ├── song_select.py   # Song selection
│   │   ├── replace.py       # Replacement audio selection
│   │   └── progress.py      # Replacement progress
│   ├── preview_player.py    # Song preview extraction and playback
│   ├── signals.py           # Qt signals
│   ├── styles.py            # UI styling
│   └── widgets.py           # Custom widgets
├── tools/                   # Bundled audio utilities and libraries
├── tests/                   # Regression tests
└── assets/                  # Application assets
    ├── fonts/               # Custom fonts
    └── radio/               # Radio station images
```

## How It Works

The application provides a simple workflow:

1. Select your GTA IV installation directory
2. Choose your replacement method (FusionFix is recommended for safety)
3. Choose a radio station
4. Select the song you want to replace
5. Choose your new song file
6. Wait for the process to complete

## Requirements

- Grand Theft Auto IV (version 1.0.4.0, 1.0.4r2, 1.0.6.0, 1.0.7.0, 1.0.8.0, 1.2.0.32, 1.2.0.43, or 1.2.0.59)
- Python 3.6 or higher
- Required Python packages (see dependencies)
- pyrpfiv library
- FusionFix (Optional but recommended)

## File Format Support

The application handles audio conversion automatically, but for best results, input audio files should be:

- High quality (at least 192kbps)
- Stereo audio
- Common formats (MP3, WAV, etc.)

## Troubleshooting & Uninstalling

### If using FusionFix (Recommended)
If you encounter issues or want to revert a radio station to its original state:
1. Navigate to your GTA IV folder -> `update` -> `pc` -> `audio` -> `sfx`.
2. Delete the `.rpf` file corresponding to the radio station (e.g., `radio_vladivostok.rpf`).
3. Navigate to `update` -> `pc` -> `audio` -> `config` and delete `sounds.dat15`. **Note: This will revert song length metadata for all modified stations.**
4. The game will automatically revert to using the original vanilla files.

### If using Direct Replacement
To revert changes, you must restore the backup files you created before modding.
**Files modified by this method:**
- Radio .rpf files in `\pc\audio\sfx`
- `\pc\audio\config\sounds.dat15` (for correct timestamping)

If you didn't create backups, you may need to verify game files via Steam/Rockstar Launcher to restore original files.

## Contributing

Support in maintaining and updating this tool is appreciated, especially for:

- Testing and adding support for Episodes from Liberty City (EFLC)
- Improving compatibility with different game versions
- Bug fixes and feature enhancements

## Acknowledgments

This project utilizes several third-party tools and libraries:

### RAGE Audio Toolkit + Audio Editor

- Created by [AndrewMulti](https://github.com/AndrewMulti)
- Repository: [RAGE-Audio-Toolkit](https://github.com/AndrewMulti/RAGE-Audio-Toolkit/tree/main)
- Used for audio file processing and conversion

### BASS Audio Library

- Developed by [Un4seen Developments](https://www.un4seen.com/)
- Components used:
  - BASS: Core audio library
  - BASSmix: Audio mixing functionality
  - BASSenc: Audio encoding capabilities

### IV Audio Editor (ivam.exe)

- Created by [AndrewMulti](https://github.com/AndrewMulti)
- Used for metadata editing
- Handles conversion of sounds.dat15 to JSON and back
- Integrated with update_song_length.py for metadata updates

### GTA Forums Community

- Special thanks to [MeshugaPalejo](https://gtaforums.com/profile/1170841-meshugapalejo/) for their comprehensive [guide on replacing radio songs](https://gtaforums.com/topic/977470-guide-to-replacing-songs-on-existing-radio-stations/)

This tool automates the manual processes described in the guide

## Disclaimer

This project includes radio station logos from _Grand Theft Auto IV_, originally created by Rockstar Games. These logos are provided for identification and visual purposes only.

The logos were sourced from [HQ Radio Icons 1.2 by Sborges98](https://www.gtainside.com/en/gta4/mods/107596-hq-radio-icons-1-2) and are used under the belief that their inclusion qualifies as **fair use** under copyright law. Specifically:

- The logos are presented in a non-commercial, fan-made project.
- Their use is limited to aiding users in identifying radio stations within the game.
- This project does not include any other proprietary game assets or facilitate piracy.
- This project does not facilitate piracy, circumvent DRM protections, or include any copyrighted game files, aside from third-party assets used under the belief of fair use.

If you are the copyright holder and have concerns about this use, please contact me, and I will address the issue promptly.

## Notes

- Always backup your game files if using Direct Replacement
- Ensure you have proper permissions to modify game files
- Compatible with GTA IV version 1.0.4.0, 1.0.4r2, 1.0.6.0, 1.0.7.0, 1.0.8.0, 1.2.0.32, 1.2.0.43, or 1.2.0.59

## License

This project is licensed under the MIT License.

You are free to use, modify, and distribute this software, provided that proper attribution is given to the original author. This software is provided "as is," without warranty of any kind, express or implied, including but not limited to the warranties of merchantability, fitness for a particular purpose, and noninfringement.

See the [LICENSE](LICENSE) file for the full license text.
