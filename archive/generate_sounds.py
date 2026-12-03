#!/usr/bin/env python3
"""
Generate unique notification sounds for GaTorrent
Each download type gets its own distinct sound for 'added' and 'completed' events.
"""

import numpy as np
import wave
import os

def generate_tone(frequency, duration, sample_rate=22050, volume=0.3):
    """Generate a simple sine wave tone"""
    frames = int(duration * sample_rate)
    arr = np.sin(2 * np.pi * frequency * np.linspace(0, duration, frames))
    arr = (arr * volume * 32767).astype(np.int16)
    return arr

def generate_beep_sequence(frequencies, durations, sample_rate=22050, volume=0.3):
    """Generate a sequence of beeps with different frequencies"""
    result = np.array([], dtype=np.int16)
    
    for freq, dur in zip(frequencies, durations):
        if freq == 0:  # Silence
            frames = int(dur * sample_rate)
            silence = np.zeros(frames, dtype=np.int16)
            result = np.concatenate([result, silence])
        else:
            tone = generate_tone(freq, dur, sample_rate, volume)
            result = np.concatenate([result, tone])
    
    return result

def save_wav_file(filename, audio_data, sample_rate=22050):
    """Save audio data as a WAV file"""
    with wave.open(filename, 'w') as wav_file:
        wav_file.setnchannels(1)  # Mono
        wav_file.setsampwidth(2)  # 16-bit
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(audio_data.tobytes())

def main():
    # Create sounds directory
    sounds_dir = os.path.join(os.path.dirname(__file__), "Art", "sounds")
    os.makedirs(sounds_dir, exist_ok=True)
    
    print("Generating notification sounds...")
    
    # Sound definitions - each type gets unique frequencies and patterns
    sounds = {
        # YouTube sounds - video-like smooth tones
        'youtube_added.wav': {
            'freqs': [523, 659, 784],  # C, E, G major chord progression
            'durs': [0.15, 0.15, 0.2],
            'volume': 0.25
        },
        'youtube_complete.wav': {
            'freqs': [523, 659, 784, 1047],  # C, E, G, C octave - completion fanfare
            'durs': [0.1, 0.1, 0.1, 0.3],
            'volume': 0.3
        },
        
        # Magnet/Torrent sounds - deeper, mechanical beeps (bell for completion)
        'magnet_added.wav': {
            'freqs': [349, 0, 349],  # F note with pause - simple confirmation
            'durs': [0.1, 0.05, 0.1],
            'volume': 0.3
        },
        'magnet_complete.wav': {
            'freqs': [880, 1047, 1319, 1568],  # Bell-like high frequencies (A, C, E, G)
            'durs': [0.15, 0.15, 0.15, 0.25],
            'volume': 0.35  # Slightly louder for bell effect
        },
        
        # SoundCloud sounds - audio-focused, musical tones
        'soundcloud_added.wav': {
            'freqs': [440, 554],  # A, C# - pleasant musical interval
            'durs': [0.12, 0.18],
            'volume': 0.25
        },
        'soundcloud_complete.wav': {
            'freqs': [440, 554, 659, 880],  # Musical progression A, C#, E, A
            'durs': [0.08, 0.08, 0.08, 0.25],
            'volume': 0.3
        },
        
        # Other URL downloads - neutral, tech-like beeps
        'url_added.wav': {
            'freqs': [698, 0, 698],  # F# with pause
            'durs': [0.08, 0.04, 0.08],
            'volume': 0.25
        },
        'url_complete.wav': {
            'freqs': [698, 880, 1047],  # F#, A, C - tech completion
            'durs': [0.1, 0.1, 0.2],
            'volume': 0.3
        },
        
        # Spotify sounds - premium/rich tones
        'spotify_added.wav': {
            'freqs': [587, 740],  # D, F# - sophisticated interval
            'durs': [0.15, 0.15],
            'volume': 0.25
        },
        'spotify_complete.wav': {
            'freqs': [587, 740, 932, 1175],  # Rich harmonic progression
            'durs': [0.08, 0.08, 0.08, 0.25],
            'volume': 0.3
        },
        
        # Instagram sounds - quick, modern chirps
        'instagram_added.wav': {
            'freqs': [1047, 0, 1319],  # High C, pause, E - quick chirp
            'durs': [0.06, 0.02, 0.08],
            'volume': 0.25
        },
        'instagram_complete.wav': {
            'freqs': [1047, 1319, 1568, 2093],  # Ascending high notes
            'durs': [0.06, 0.06, 0.06, 0.2],
            'volume': 0.3
        },
        
        # TikTok sounds - playful, bouncy tones
        'tiktok_added.wav': {
            'freqs': [784, 659, 784],  # G, E, G - bouncy pattern
            'durs': [0.08, 0.08, 0.12],
            'volume': 0.25
        },
        'tiktok_complete.wav': {
            'freqs': [784, 659, 523, 659, 784],  # Playful melody
            'durs': [0.06, 0.06, 0.06, 0.06, 0.15],
            'volume': 0.3
        },
        
        # Facebook sounds - social, warm tones
        'facebook_added.wav': {
            'freqs': [523, 659],  # C, E - warm major third
            'durs': [0.12, 0.15],
            'volume': 0.25
        },
        'facebook_complete.wav': {
            'freqs': [523, 659, 784, 659],  # C, E, G, E - friendly pattern
            'durs': [0.08, 0.08, 0.08, 0.15],
            'volume': 0.3
        }
    }
    
    # Generate all sound files
    for filename, config in sounds.items():
        filepath = os.path.join(sounds_dir, filename)
        
        audio_data = generate_beep_sequence(
            config['freqs'], 
            config['durs'], 
            volume=config['volume']
        )
        
        save_wav_file(filepath, audio_data)
        print(f"Generated: {filename}")
    
    print(f"\nAll {len(sounds)} notification sounds generated successfully!")
    print(f"Sounds saved to: {sounds_dir}")

if __name__ == "__main__":
    main()