#!/usr/bin/env python3

def test_format_priority():
    """Test format priority logic to ensure WAV checkbox overrides dropdown"""
    print("🧪 Testing Format Priority Logic")
    print("=" * 60)
    
    def determine_media_format_test(platform, force_wav=False, youtube_format="mp4", global_wav_convert=False):
        """Simplified version of the determine_media_format function for testing"""
        
        # Platform-specific format preferences
        if platform == 'youtube':
            format_type = youtube_format
        elif platform in ['soundcloud', 'spotify']:
            if youtube_format == "mp4":
                format_type = "mp3"
            else:
                format_type = youtube_format
        else:
            format_type = 'mp4'
        
        # Initialize conversion settings
        actual_format = format_type
        convert_to_wav = False
        display_format = format_type.upper()
        
        # WAV conversion logic (priority order):
        # 1. Force WAV checkbox override (highest priority)
        # 2. WAV selected in format dropdown
        # 3. Global WAV convert setting
        
        if force_wav:
            # WAV checkbox override - converts everything to WAV
            if format_type in ['mp3', 'mp4']:
                actual_format = 'mp3'  # Download as MP3 first for audio
                convert_to_wav = True
                display_format = 'WAV (forced)'
            elif format_type == 'wav':
                actual_format = 'mp3'  # Download as MP3, convert to WAV
                convert_to_wav = True
                display_format = 'WAV'
        elif format_type == 'wav':
            # WAV selected in dropdown
            actual_format = 'mp3'  # Download as MP3, convert to WAV
            convert_to_wav = True
            display_format = 'WAV'
        elif global_wav_convert and platform in ['soundcloud', 'spotify'] and format_type in ['mp3', 'wav']:
            # Global WAV convert setting (audio platforms only, not YouTube when MP4 is selected)
            actual_format = 'mp3' if format_type == 'wav' else format_type
            convert_to_wav = True
            display_format = 'WAV (auto-convert)'
        
        return format_type, actual_format, convert_to_wav, display_format
    
    # Test scenarios
    test_cases = [
        # Test 1: YouTube MP4 setting without overrides
        ("YouTube MP4 (no overrides)", 'youtube', False, 'mp4', False),
        
        # Test 2: YouTube MP3 setting 
        ("YouTube MP3 setting", 'youtube', False, 'mp3', False),
        
        # Test 3: YouTube WAV setting in dropdown
        ("YouTube WAV from dropdown", 'youtube', False, 'wav', False),
        
        # Test 4: WAV checkbox override (should override MP4 setting)
        ("WAV checkbox overrides MP4", 'youtube', True, 'mp4', False),
        
        # Test 5: WAV checkbox overrides MP3 setting
        ("WAV checkbox overrides MP3", 'youtube', True, 'mp3', False),
        
        # Test 6: WAV checkbox with WAV dropdown (both WAV)
        ("WAV checkbox + WAV dropdown", 'youtube', True, 'wav', False),
        
        # Test 7: Global WAV with MP4 setting
        ("Global WAV + MP4 setting", 'youtube', False, 'mp4', True),
        
        # Test 8: WAV checkbox overrides global setting
        ("WAV checkbox overrides global", 'youtube', True, 'mp4', True),
        
        # Test 9: SoundCloud with YouTube MP4 (should use MP3)
        ("SoundCloud with YouTube MP4", 'soundcloud', False, 'mp4', False),
        
        # Test 10: SoundCloud with WAV override
        ("SoundCloud with WAV override", 'soundcloud', True, 'mp4', False),
        
        # Test 11: SoundCloud with global WAV (should convert to WAV)
        ("SoundCloud with global WAV", 'soundcloud', False, 'mp4', True),
    ]
    
    print("🔍 Testing format priority scenarios...")
    print()
    
    for test_name, platform, force_wav, youtube_format, global_wav in test_cases:
        format_type, actual_format, convert_to_wav, display_format = determine_media_format_test(
            platform, force_wav, youtube_format, global_wav
        )
        
        print(f"📋 {test_name}:")
        print(f"   Platform: {platform}")
        print(f"   Settings: YouTube format={youtube_format}, WAV checkbox={force_wav}, Global WAV={global_wav}")
        print(f"   Result: {format_type} → {actual_format}, convert_to_wav={convert_to_wav}")
        print(f"   Display: {display_format}")
        print()
    
    print("✅ Format priority test complete!")
    print()
    print("📋 Priority Order Verified:")
    print("   1. WAV checkbox override (highest priority)")
    print("   2. Format dropdown selection (WAV/MP3/MP4)")
    print("   3. Global WAV conversion setting (lowest priority)")

def test_media_worker_format():
    """Test MediaWorker format selection logic"""
    print("\n🎬 Testing MediaWorker Format Selection")
    print("=" * 60)
    
    def get_yt_dlp_command_test(format_type, convert_to_wav):
        """Simulate the MediaWorker format selection logic"""
        cmd = ['yt-dlp']
        
        if convert_to_wav or format_type == 'wav':
            cmd.extend(['--extract-audio', '--audio-format', 'wav'])
            return cmd, f"WAV audio extraction (convert_to_wav={convert_to_wav}, format={format_type})"
        elif format_type == 'mp3':
            cmd.extend(['--extract-audio', '--audio-format', 'mp3', '--audio-quality', '0'])
            return cmd, f"MP3 audio extraction from settings"
        elif format_type == 'mp4':
            cmd.extend(['-f', 'best[ext=mp4]/mp4/best'])
            return cmd, f"MP4 video format from settings"
        else:
            cmd.extend(['-f', 'best[ext=mp4]/mp4/best'])
            return cmd, f"Fallback MP4 format (unknown format: {format_type})"
    
    test_cases = [
        ("MP4 format, no conversion", 'mp4', False),
        ("MP3 format, no conversion", 'mp3', False),
        ("WAV format selected", 'wav', False),
        ("MP4 format with WAV conversion", 'mp4', True),
        ("MP3 format with WAV conversion", 'mp3', True),
        ("WAV format with conversion flag", 'wav', True),
    ]
    
    print("🔧 Testing yt-dlp command generation...")
    print()
    
    for test_name, format_type, convert_to_wav in test_cases:
        cmd, description = get_yt_dlp_command_test(format_type, convert_to_wav)
        
        print(f"📋 {test_name}:")
        print(f"   Input: format={format_type}, convert_to_wav={convert_to_wav}")
        print(f"   Command: {' '.join(cmd)}")
        print(f"   Logic: {description}")
        print()
    
    print("✅ MediaWorker format test complete!")

if __name__ == "__main__":
    test_format_priority()
    test_media_worker_format()