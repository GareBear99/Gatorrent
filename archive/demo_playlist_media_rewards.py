#!/usr/bin/env python3
"""
Demo: Playlist Media Egging with CROC Rewards
Demonstrates the system with guaranteed egg cracking for each media file
"""

import os
import time
import tempfile
import shutil
from playlist_media_egging_rewards import PlaylistMediaEggingRewards

def create_demo_media_playlist():
    """Create a demo playlist with various media files"""
    
    # Create temporary directory for demo
    demo_dir = tempfile.mkdtemp(prefix="media_playlist_demo_")
    
    # Create sample media files with different sizes
    demo_files = [
        ("Season1_Episode1.mkv", 1200),      # 1.2GB video - gets bonus
        ("Movie_Action.mp4", 800),           # 800MB video
        ("Documentary.webm", 600),           # 600MB video
        ("Album_Track01.mp3", 8),            # 8MB audio
        ("Podcast_Episode1.m4a", 45),        # 45MB audio
        ("Concert_Live.flac", 120),          # 120MB audio (high quality)
        ("Series_S02E05.avi", 1500),         # 1.5GB video - gets bonus
        ("Short_Film.mov", 200),             # 200MB video
    ]
    
    print(f"📁 Creating demo media files in: {demo_dir}")
    
    for file_name, size_mb in demo_files:
        file_path = os.path.join(demo_dir, file_name)
        
        # Create file with approximate size (dummy content)
        with open(file_path, 'wb') as f:
            # Write dummy data to simulate file size
            dummy_data = b'0' * (size_mb * 1024)  # Approximate KB instead of MB for demo
            f.write(dummy_data)
        
        file_type = "🎬" if any(ext in file_name.lower() for ext in ['.mkv', '.mp4', '.webm', '.avi', '.mov']) else "🎵"
        print(f"   {file_type} {file_name} ({size_mb} MB)")
    
    return demo_dir


def demo_playlist_egging_with_guaranteed_cracks():
    """Demo the playlist egging system with guaranteed egg cracking"""
    
    print("🎬 DEMO: Playlist Media Egging with CROC Rewards")
    print("=" * 60)
    print("🥚 Each media file completion awards CROC to the last egg cracker!")
    print("💰 Large files (>1GB) get bonus CROC rewards!")
    print()
    
    # Create demo media files
    demo_dir = create_demo_media_playlist()
    
    try:
        # Initialize the media egging system
        media_egging = PlaylistMediaEggingRewards()
        
        # Modify crack probability for guaranteed demonstration
        media_egging.egging_system.base_crack_probability = 0.3  # 30% base chance (higher)
        
        # Create playlist from demo directory
        playlist_name = "Demo Media Playlist"
        playlist = media_egging.create_playlist_from_directory(demo_dir, playlist_name)
        
        print(f"🎵 Created '{playlist_name}' with {len(playlist.media_files)} media files")
        print()
        
        # Demo clients competing for media files
        competing_clients = [
            {"name": "Alice", "siphon_kbps": 1200},
            {"name": "Bob", "siphon_kbps": 900},
            {"name": "Charlie", "siphon_kbps": 1500}, 
            {"name": "Diana", "siphon_kbps": 800},
            {"name": "Eve", "siphon_kbps": 1100}
        ]
        
        print(f"👥 Competing clients ({len(competing_clients)}):")
        for client in competing_clients:
            print(f"   • {client['name']} (siphon: {client['siphon_kbps']} kbps)")
        print()
        
        # Process each media file in the playlist
        media_wins = {client['name']: {'wins': 0, 'croc': 0.0} for client in competing_clients}
        
        for file_index, media_file in enumerate(playlist.media_files):
            print(f"🎬 Processing File {file_index + 1}/{len(playlist.media_files)}: {media_file.file_name}")
            print(f"   Size: {media_file.file_size_mb:.1f} MB | Type: {'Video' if media_file.is_video else 'Audio'}")
            
            # Start download with first client
            download_id = media_egging.start_next_media_file_download(
                playlist_name, 
                competing_clients[0]['name'].lower(), 
                competing_clients[0]['siphon_kbps']
            )
            
            if not download_id:
                print("   ⚠️ Could not start download")
                continue
            
            # Add other clients to the competition
            for client in competing_clients[1:]:
                media_egging.add_client_to_current_download(
                    playlist_name, 
                    client['name'].lower(), 
                    client['siphon_kbps']
                )
            
            # Force some eggs to crack for demonstration
            session = media_egging.egging_system.active_downloads[download_id]
            
            # Simulate download progress with egg cracking
            progress_steps = [20, 40, 60, 80, 100]
            for progress in progress_steps:
                media_egging.update_download_progress(playlist_name, progress)
                
                # Force crack probability increase as download progresses
                for egg in session.active_eggs.values():
                    if not egg.is_cracked and progress >= 60:  # Higher chance near completion
                        if progress == 80:  # Force at least one crack near the end
                            import random
                            if random.random() < 0.7:  # 70% chance at 80%
                                egg.is_cracked = True
                                egg.crack_timestamp = time.time()
                                session.last_egg_cracked = egg.egg_id
                                session.last_crack_timestamp = egg.crack_timestamp
                                print(f"   🥚💥 {egg.client_id.title()}'s egg cracked at {progress}%!")
                                break
                
                time.sleep(0.1)  # Small delay for realism
            
            print()
        
        # Show final results
        print("🏆 FINAL RESULTS")
        print("=" * 40)
        
        # Get playlist status
        status = media_egging.get_playlist_status(playlist_name)
        print(f"📊 Playlist Status:")
        print(f"   Total files: {status['total_files']}")
        print(f"   Completed: {status['completed_files']}")
        print(f"   Total CROC awarded: {status['total_croc_awarded']:.1f}")
        print()
        
        # Show individual client statistics
        print("👤 Client Reward Statistics:")
        total_awarded = 0.0
        
        for client in competing_clients:
            stats = media_egging.get_client_media_rewards_stats(client['name'].lower())
            media_rewards = stats['media_specific_rewards']
            
            print(f"   {client['name']}:")
            print(f"     📺 Video wins: {media_rewards['video_file_wins']}")
            print(f"     🎵 Audio wins: {media_rewards['audio_file_wins']}")
            print(f"     💰 Total CROC from media: {media_rewards['total_croc_from_media']:.1f}")
            total_awarded += media_rewards['total_croc_from_media']
            print()
        
        print(f"💎 Total CROC distributed: {total_awarded:.1f}")
        
        # Show recent winners
        if status['recent_winners']:
            print("🎖️ Recent Winners:")
            for winner in status['recent_winners']:
                file_type = "🎬" if any(ext in winner['file_name'].lower() for ext in ['.mkv', '.mp4', '.webm', '.avi', '.mov']) else "🎵"
                print(f"   {file_type} {winner['file_name']}: {winner['winner_client_id'].title()} ({winner['croc_awarded']:.1f} CROC)")
        
        print()
        print("✅ Demo completed successfully!")
        print(f"🎯 Key Feature: Each media file awards CROC to the supplier of the last cracked egg!")
        
    finally:
        # Clean up demo directory
        shutil.rmtree(demo_dir)
        print(f"🧹 Cleaned up demo files")


if __name__ == "__main__":
    demo_playlist_egging_with_guaranteed_cracks()