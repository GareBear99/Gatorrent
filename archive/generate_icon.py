#!/usr/bin/env python3
"""
Generate ICO file from PNG image for Gatorrent
Creates multiple sizes for Windows compatibility
"""

import os
import sys
from PIL import Image

def create_ico_from_png(png_path, ico_path):
    """Create ICO file with multiple sizes from PNG"""
    try:
        # Open the original image
        with Image.open(png_path) as img:
            print(f"📸 Loading image: {os.path.basename(png_path)}")
            print(f"   Original size: {img.size}")
            
            # Convert to RGBA if not already
            if img.mode != 'RGBA':
                img = img.convert('RGBA')
            
            # Standard ICO sizes for Windows compatibility
            icon_sizes = [
                (16, 16),   # Small taskbar/explorer
                (24, 24),   # Small toolbar
                (32, 32),   # Medium toolbar/explorer
                (48, 48),   # Large explorer
                (64, 64),   # Extra large explorer
                (128, 128), # Jumbo explorer
                (256, 256)  # Vista/Win7+ large
            ]
            
            # Create resized versions
            icon_images = []
            for size in icon_sizes:
                # Use high-quality resampling
                resized = img.resize(size, Image.LANCZOS)
                icon_images.append(resized)
                print(f"   ✓ Created {size[0]}x{size[1]} version")
            
            # Save as ICO
            icon_images[0].save(
                ico_path,
                format='ICO',
                sizes=[(img.width, img.height) for img in icon_images],
                append_images=icon_images[1:]
            )
            
            print(f"🎉 Successfully created: {os.path.basename(ico_path)}")
            print(f"   Location: {ico_path}")
            print(f"   Sizes included: {', '.join([f'{s[0]}x{s[1]}' for s in icon_sizes])}")
            
            return True
            
    except Exception as e:
        print(f"❌ Error creating ICO file: {e}")
        return False

def main():
    """Main function to generate ICO"""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    art_dir = os.path.join(script_dir, "Art")
    
    # Look for PNG files in Art directory
    png_files = [f for f in os.listdir(art_dir) if f.lower().endswith('.png')]
    
    if not png_files:
        print("❌ No PNG files found in Art directory")
        return False
    
    # Use the first PNG file found
    png_file = png_files[0]
    png_path = os.path.join(art_dir, png_file)
    
    # Create ICO file with same base name
    ico_name = os.path.splitext(png_file)[0] + ".ico"
    ico_path = os.path.join(art_dir, ico_name)
    
    # Also create a simple "gatorrent.ico" for easy reference
    simple_ico_path = os.path.join(art_dir, "gatorrent.ico")
    
    print("🐊 Gatorrent Icon Generator")
    print("=" * 40)
    
    # Create the ICO file
    if create_ico_from_png(png_path, ico_path):
        # Also create a copy with simple name
        try:
            import shutil
            shutil.copy2(ico_path, simple_ico_path)
            print(f"📁 Also created: gatorrent.ico")
        except Exception as e:
            print(f"⚠️  Could not create simple copy: {e}")
        
        return True
    
    return False

if __name__ == "__main__":
    # Try to import PIL
    try:
        from PIL import Image
    except ImportError:
        print("❌ PIL (Pillow) is required to generate ICO files")
        print("   Install it with: pip install Pillow")
        sys.exit(1)
    
    success = main()
    if not success:
        sys.exit(1)
    
    print("\n✅ Icon generation complete!")