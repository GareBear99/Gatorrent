# Gatorrent Art Assets

This directory contains the visual assets for Gatorrent.

## Files

### Icons
- **gatorrent.ico** - Main application icon (Windows ICO format)
  - Contains multiple sizes: 16x16, 24x24, 32x32, 48x48, 64x64, 128x128, 256x256
  - Used by main application, splash screen, installer, and media player windows
  
- **ChatGPT Image Oct 7, 2025, 06_33_38 PM.ico** - Original generated icon file
  - Same as gatorrent.ico but with original filename

### Source Images
- **ChatGPT Image Oct 7, 2025, 06_33_38 PM.png** - Original high-resolution image (1024x1024)
  - Source image used to generate the ICO files
  - PNG format with transparency support

## Usage

The icon is automatically loaded by the application if present in this directory. The application looks for `gatorrent.ico` in the Art folder relative to the main script.

## Regenerating Icons

If you replace the PNG source image, run the icon generator to create new ICO files:

```bash
python3 generate_icon.py
```

This will create multiple sizes optimized for different uses and Windows compatibility.

## Icon Features

- **High Quality**: Multiple sizes ensure sharp display at any scale
- **Transparency**: Supports alpha channel for modern UI integration  
- **Windows Compatible**: Standard ICO format works across all Windows versions
- **Cross-Platform**: Also works on macOS and Linux with Qt applications

The Gatorrent logo/icon helps with:
- Application identification in taskbar
- Window title bars
- System notifications
- File associations (when configured)
- Professional appearance across all platforms