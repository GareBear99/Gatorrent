# Gatorrent — NOT RELEASED (awaiting Gary)

Pool + siphon + egging are built and locally tested; crypto deployment
is deferred (Pi model: earn in-platform first, validate earned amounts,
deploy tokens after). Siphon is a fixed 2% of verified bandwidth under
a 5 Mbps cap (the cap, not the take). Verified receipts only — never
self-reported. Forced reset: new owner key, all clients adhere.
Supplies canonical: DINO 2,100,000 / CROC 21,000,000 / GAT 10,500,000.
No release until Gary runs init-root offline, ships only the public
pool_trust.json, tests locally, and explicitly approves. See
POOLED_SERVER.md.

# Gatorrent - Full UI Torrent Client with Video Player

A feature-rich BitTorrent client with integrated video player and YouTube/SoundCloud downloading. Donation QR/address slots exist but ship empty until Gary configures real addresses; no donation address is bundled.

## Features

- 🎬 **Integrated Video Player**: Built-in VLC-based video player with full controls
- 🌊 **Torrent Client**: Full-featured BitTorrent client with seeding support
- 📱 **YouTube Downloader**: Download videos and playlists from YouTube
- 🎨 **Multiple Themes**: Dark, Light, and Grey themes
- 💰 **Donation System**: QR code support for cryptocurrency donations
- 🔔 **Smart Notifications**: Different notification sounds and styles
- 📁 **Folder Management**: Organize downloads by torrent
- 🔍 **Media Detection**: Automatically find and play media files

## Requirements

### System Requirements
- **Python 3.10 or higher** (the versions actually exercised locally)
- **Operating System**: macOS on Intel and Linux are the locally tested
  paths; Windows has a source/build kit and run.bat but no tested
  Windows binary yet, so Windows support is not yet proven

### Required Software
- **VLC Media Player**: Download from [videolan.org](https://www.videolan.org/vlc/)
  - macOS: Install VLC.app in `/Applications/`
  - Windows: Install to default location
  - Linux: Install via package manager

## Installation

### Quick Setup (Recommended)

1. **Clone or download** this repository
2. **Run the setup script**:
   ```bash
   python3 setup.py
   ```
3. **Run the application**:
   - **macOS/Linux**: `./run.sh`
   - **Windows**: `run.bat`

### Manual Installation

#### 1. Create Virtual Environment
```bash
python3 -m venv venv

# Activate virtual environment:
# macOS/Linux:
source venv/bin/activate
# Windows:
venv\Scripts\activate
```

#### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

#### 3. Platform-Specific Setup

**macOS:**
```bash
# Install VLC (if not already installed)
brew install --cask vlc
# or download from https://www.videolan.org/vlc/
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get update
sudo apt-get install python3-dev python3-pip vlc libtorrent-dev
```

**Linux (Fedora/CentOS):**
```bash
sudo dnf install python3-devel python3-pip vlc libtorrent-devel
```

**Linux (Arch):**
```bash
sudo pacman -S python python-pip vlc libtorrent
```

**Windows:**
- Install VLC from [videolan.org](https://www.videolan.org/vlc/)
- Dependencies will be installed automatically via pip

#### 4. Run the Application
```bash
python Main.py
```

## QR Code Setup

To display QR codes for cryptocurrency donations:

1. **Create PNG files** in the `donations/` folder:
   - `BTC.png` - Bitcoin QR code
   - `ETH.png` - Ethereum QR code  
   - `TRX.png` - Tron QR code
   - `RVN.png` - Ravencoin QR code
   - `ATOM.png` - Cosmos QR code

2. **Update wallet addresses** in corresponding text files:
   - `donations/BTC.txt`
   - `donations/ETH.txt`
   - `donations/TRX.txt`
   - `donations/RVN.txt`
   - `donations/ATOM.txt`

3. QR code buttons (📱) will automatically appear next to cryptocurrencies that have PNG files available.

## Usage

### Adding Torrents
- Click **"+ Add Torrent"** button
- Paste magnet link, torrent file URL, or browse for .torrent file
- Configure seeding and download path
- Click **"Download"**

### Video Player
- Click **▶ Play** button on any completed torrent
- Use integrated controls for playback
- Navigate between files with Previous/Next buttons
- Toggle fullscreen with 🖥 button

### YouTube Downloads
- Click **"+ Add Torrent"** and select **"YouTube"** tab
- Paste YouTube video or playlist URL
- Choose format (MP4, MP3, WAV)
- Click **"Add Download"**

### Themes
- Click **⚙ Settings** → Select theme → **Save**
- Choose from Dark, Light, or Grey themes
- Notifications adapt to selected theme

## File Structure

```
gatorrent/
├── Main.py                 # Main application (original player included)
├── setup.py                # Creates ./venv, installs requirements.txt
├── run.sh                  # macOS/Linux launcher
├── run.bat                 # Windows launcher (untested binary path)
├── requirements.txt        # Python dependencies
├── pooled_server.py        # Pool, rendezvous, verified receipts
├── pool_client.py          # Pool client / siphon participation
├── earning_ledger.py       # In-platform egging credit
├── ad_portal.py            # Single ad window, house fallback
├── ad_config.json          # Bundled house creatives
├── browser_dashboard.py    # Browser home / direct pool detection
├── gatorrent_tutorial.py   # First-run tutorial
├── updater.py              # Update check (never auto-installs)
├── tokens/                 # Token contracts; nothing deployed
├── donations/              # Empty until Gary configures addresses
└── README.md
```

## Troubleshooting

### Common Issues

**VLC Not Found:**
- Ensure VLC is installed in the standard location
- macOS: `/Applications/VLC.app`
- Windows: `C:\Program Files\VideoLAN\VLC\`
- Linux: Install via package manager

**Python Version Issues:**
- Ensure Python 3.8+ is installed
- Use `python3` command on macOS/Linux
- Use `python` command on Windows

**Permission Errors (macOS/Linux):**
```bash
chmod +x run.sh
chmod +x setup.py
```

**Missing Dependencies:**
```bash
# Reinstall all dependencies
pip install --force-reinstall -r requirements.txt
```

### Platform-Specific Issues

**macOS:**
- If Qt warnings appear, install system Qt: `brew install qt5`
- For M1/M2 Macs, ensure you're using ARM-compatible Python

**Linux:**
- Install development headers: `sudo apt-get install python3-dev`
- For audio issues: `sudo apt-get install pulseaudio`

**Windows:**
- Ensure Visual C++ redistributables are installed
- Use Command Prompt as Administrator if needed

## Advanced Configuration

### Custom Download Paths
- Set per-torrent download paths in Settings
- Use folder button (📂) to browse to specific locations

### Notification Settings
- Toggle system notifications in the notifications panel
- Customize notification sounds per event type

### Video Player Settings
- VLC will use system-wide preferences
- Adjust audio/video settings in VLC preferences

## Development

### Running from Source
```bash
git clone <repository-url>
cd gatorrent_full_ui_with_qr
python3 setup.py
./run.sh  # or run.bat on Windows
```

### Dependencies Overview
- **PyQt5**: GUI framework
- **python-vlc**: Video playback
- **libtorrent**: BitTorrent protocol
- **yt-dlp**: YouTube downloading
- **qrcode**: QR code generation
- **requests**: HTTP requests
- **plyer**: System notifications

## License

This project is provided as-is for educational and personal use.

## Support

For issues and support:
1. Check the troubleshooting section above
2. Ensure all dependencies are properly installed
3. Verify VLC is installed and accessible
4. Check the application logs in the logs directory