#!/usr/bin/env python3
"""
Egging Client
Client script for interacting with the integrated self-sustaining egging VPS server
"""

import asyncio
import json
import time
import hashlib
import uuid
import logging
import requests
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EggingClient:
    """Client for interacting with integrated egging VPS server"""
    
    def __init__(self, server_url: str = "http://localhost:8084", client_id: Optional[str] = None):
        self.server_url = server_url
        self.client_id = client_id or f"egging_client_{uuid.uuid4().hex[:8]}"
        
        # Client state tracking
        self.download_history = []
        self.bandwidth_stats = {
            'current_upload_mb_s': 0.0,
            'current_download_mb_s': 0.0,
            'peak_upload_mb_s': 0.0,
            'peak_download_mb_s': 0.0,
            'total_uploads': 0,
            'total_downloads': 0
        }
        
        # Egging log tracking
        self.egging_entries = []
        self.total_eggs_used = 0.0
        self.total_power_contributed = 0.0
        
        # VPS allocation tracking
        self.vps_allocation = {
            'base_allocation': 0.0,
            'egging_bonus': 0.0,
            'total_allocation': 0.0,
            'last_update': 0.0
        }
        
        logger.info(f"🥚 Egging Client initialized")
        logger.info(f"   🆔 Client ID: {self.client_id}")
        logger.info(f"   🌐 Server: {self.server_url}")
    
    async def report_bandwidth(self, upload_mb_s: float, download_mb_s: float) -> Dict:
        """Report current bandwidth to server for VPS allocation calculation"""
        try:
            data = {
                'client_id': self.client_id,
                'upload_mb_s': upload_mb_s,
                'download_mb_s': download_mb_s
            }
            
            response = requests.post(
                f"{self.server_url}/api/client_bandwidth_report",
                json=data,
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                if result['success']:
                    # Update local VPS allocation tracking
                    self.vps_allocation.update(result['vps_allocation'])
                    self.vps_allocation['last_update'] = time.time()
                    
                    # Update bandwidth stats
                    self.bandwidth_stats['current_upload_mb_s'] = upload_mb_s
                    self.bandwidth_stats['current_download_mb_s'] = download_mb_s
                    self.bandwidth_stats['peak_upload_mb_s'] = max(
                        self.bandwidth_stats['peak_upload_mb_s'], upload_mb_s
                    )
                    self.bandwidth_stats['peak_download_mb_s'] = max(
                        self.bandwidth_stats['peak_download_mb_s'], download_mb_s
                    )
                    
                    logger.info(f"📊 Bandwidth reported to server")
                    logger.info(f"   📤 Upload: {upload_mb_s:.2f} MB/s")
                    logger.info(f"   📥 Download: {download_mb_s:.2f} MB/s")
                    logger.info(f"   💰 VPS allocation: {result['vps_allocation']['total_allocation']:.6f} MB/s")
                    
                    return result
                else:
                    logger.error(f"❌ Server error: {result.get('error', 'Unknown error')}")
                    return {'success': False, 'error': result.get('error', 'Unknown error')}
            else:
                logger.error(f"❌ HTTP error {response.status_code}")
                return {'success': False, 'error': f'HTTP {response.status_code}'}
                
        except Exception as e:
            logger.error(f"❌ Failed to report bandwidth: {e}")
            return {'success': False, 'error': str(e)}
    
    async def request_hash_backed_download(self, file_hash: str, requested_speed_mb: float) -> Dict:
        """Request hash-backed download from server"""
        try:
            data = {
                'client_id': self.client_id,
                'file_hash': file_hash,
                'requested_speed_mb': requested_speed_mb
            }
            
            response = requests.post(
                f"{self.server_url}/api/request_hash_backed_download",
                json=data,
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                if result['success']:
                    logger.info(f"🎯 Hash-backed download requested")
                    logger.info(f"   📁 File hash: {file_hash[:16]}...")
                    logger.info(f"   🚀 Requested speed: {requested_speed_mb:.2f} MB/s")
                    logger.info(f"   🥚 Eggs consumed: {result['eggs_consumed']:.4f}")
                    logger.info(f"   🔗 Hash-backed eggs: {len(result['hash_backed_eggs'])}")
                    
                    return result
                else:
                    logger.error(f"❌ Server error: {result.get('error', 'Unknown error')}")
                    return result
            else:
                logger.error(f"❌ HTTP error {response.status_code}")
                return {'success': False, 'error': f'HTTP {response.status_code}'}
                
        except Exception as e:
            logger.error(f"❌ Failed to request download: {e}")
            return {'success': False, 'error': str(e)}
    
    async def complete_download(self, download_id: str, actual_speed_achieved: float) -> Dict:
        """Complete hash-backed download and report actual speed"""
        try:
            data = {
                'download_id': download_id,
                'actual_speed_achieved': actual_speed_achieved
            }
            
            response = requests.post(
                f"{self.server_url}/api/complete_download",
                json=data,
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                if result['success']:
                    logger.info(f"🎉 Download completed")
                    logger.info(f"   📊 Speed achieved: {actual_speed_achieved:.2f} MB/s")
                    logger.info(f"   ♻️ Recycled power: {result['recycled_power']:.4f} (78%)")
                    logger.info(f"   🔄 Self-sustaining cycle: ✅ Complete")
                    
                    return result
                else:
                    logger.error(f"❌ Server error: {result.get('error', 'Unknown error')}")
                    return result
            else:
                logger.error(f"❌ HTTP error {response.status_code}")
                return {'success': False, 'error': f'HTTP {response.status_code}'}
                
        except Exception as e:
            logger.error(f"❌ Failed to complete download: {e}")
            return {'success': False, 'error': str(e)}
    
    def simulate_file_download(self, file_name: str, file_size_mb: float, target_speed_mb: float) -> Dict:
        """Simulate downloading a file and track egging power generation"""
        start_time = time.time()
        
        # Generate unique download hash
        download_hash = hashlib.sha256(f"{file_name}_{self.client_id}_{start_time}".encode()).hexdigest()
        
        # Calculate eggs needed for target speed (2 eggs per MB/s)
        eggs_needed = target_speed_mb * 2.0
        
        # Simulate download process
        logger.info(f"📥 Starting download simulation: {file_name}")
        logger.info(f"   📂 Size: {file_size_mb:.1f} MB")
        logger.info(f"   🎯 Target speed: {target_speed_mb:.2f} MB/s")
        logger.info(f"   🥚 Eggs needed: {eggs_needed:.4f}")
        
        # Simulate variable download speed
        actual_speeds = []
        download_duration = file_size_mb / target_speed_mb
        samples = max(5, int(download_duration))
        
        for i in range(samples):
            # Add some variance to simulate real download
            speed_variance = 0.8 + (0.4 * (i / samples))  # Speed improves over time
            actual_speed = target_speed_mb * speed_variance
            actual_speeds.append(actual_speed)
            
            # Brief pause to simulate download time
            time.sleep(0.1)
        
        end_time = time.time()
        average_speed = sum(actual_speeds) / len(actual_speeds)
        actual_duration = end_time - start_time
        
        # Create egging entry
        egging_entry = {
            'download_hash': download_hash,
            'file_name': file_name,
            'file_size_mb': file_size_mb,
            'download_speed_mb': average_speed,
            'eggs_used_for_download': eggs_needed,
            'download_duration': actual_duration,
            'timestamp': end_time
        }
        
        # Add to egging log
        self.egging_entries.append(egging_entry)
        self.total_eggs_used += eggs_needed
        
        # Calculate power contributed (will be calculated server-side too)
        siphon_contribution = average_speed * 0.02  # 2% siphon during download
        post_download_power = eggs_needed * 1.5  # Multiplier for completed downloads
        total_power_contributed = siphon_contribution + post_download_power
        self.total_power_contributed += total_power_contributed
        
        # Update bandwidth stats
        self.bandwidth_stats['total_downloads'] += 1
        
        logger.info(f"✅ Download completed: {file_name}")
        logger.info(f"   📊 Average speed: {average_speed:.2f} MB/s")
        logger.info(f"   ⏱️ Duration: {actual_duration:.2f}s")
        logger.info(f"   🥚 Eggs used: {eggs_needed:.4f}")
        logger.info(f"   ⚡ Power contributed: {total_power_contributed:.4f}")
        
        return {
            'success': True,
            'download_hash': download_hash,
            'file_name': file_name,
            'average_speed': average_speed,
            'eggs_used': eggs_needed,
            'power_contributed': total_power_contributed,
            'egging_entry': egging_entry
        }
    
    async def upload_egging_log(self) -> Dict:
        """Upload accumulated egging log to server"""
        if not self.egging_entries:
            logger.warning("⚠️ No egging entries to upload")
            return {'success': False, 'error': 'No entries to upload'}
        
        try:
            data = {
                'client_id': self.client_id,
                'egging_entries': self.egging_entries.copy()
            }
            
            response = requests.post(
                f"{self.server_url}/api/upload_egging_log",
                json=data,
                timeout=15
            )
            
            if response.status_code == 200:
                result = response.json()
                if result['success']:
                    logger.info(f"📤 Egging log uploaded successfully")
                    logger.info(f"   📊 Entries processed: {result['processed_entries']}")
                    logger.info(f"   ⚡ Total power contributed: {result['total_power_contributed']:.4f}")
                    logger.info(f"   ♻️ Server recycled: {result['redistribution']['server_recycled']:.4f}")
                    logger.info(f"   💰 VPS allocated: {result['redistribution']['vps_allocated']:.4f}")
                    
                    # Clear uploaded entries
                    self.egging_entries.clear()
                    
                    return result
                else:
                    logger.error(f"❌ Server error: {result.get('error', 'Unknown error')}")
                    return result
            else:
                logger.error(f"❌ HTTP error {response.status_code}")
                return {'success': False, 'error': f'HTTP {response.status_code}'}
                
        except Exception as e:
            logger.error(f"❌ Failed to upload egging log: {e}")
            return {'success': False, 'error': str(e)}
    
    async def get_server_status(self) -> Dict:
        """Get comprehensive server status"""
        try:
            response = requests.get(
                f"{self.server_url}/api/system_status",
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                if result['success']:
                    return result
                else:
                    logger.error(f"❌ Server error: {result.get('error', 'Unknown error')}")
                    return result
            else:
                logger.error(f"❌ HTTP error {response.status_code}")
                return {'success': False, 'error': f'HTTP {response.status_code}'}
                
        except Exception as e:
            logger.error(f"❌ Failed to get server status: {e}")
            return {'success': False, 'error': str(e)}
    
    def get_client_status(self) -> Dict:
        """Get current client status"""
        return {
            'client_id': self.client_id,
            'bandwidth_stats': self.bandwidth_stats,
            'egging_stats': {
                'pending_entries': len(self.egging_entries),
                'total_eggs_used': self.total_eggs_used,
                'total_power_contributed': self.total_power_contributed
            },
            'vps_allocation': self.vps_allocation,
            'server_url': self.server_url
        }
    
    async def simulate_client_activity(self, duration_seconds: int = 60):
        """Simulate typical client activity for testing"""
        logger.info(f"🎮 Starting client activity simulation for {duration_seconds} seconds")
        
        start_time = time.time()
        activity_count = 0
        
        while time.time() - start_time < duration_seconds:
            activity_count += 1
            
            # Simulate bandwidth reporting (every 10 seconds)
            if activity_count % 4 == 1:
                upload_speed = 5.0 + (activity_count % 10)  # 5-15 MB/s
                download_speed = 8.0 + (activity_count % 12)  # 8-20 MB/s
                await self.report_bandwidth(upload_speed, download_speed)
            
            # Simulate file download (every 20 seconds)
            if activity_count % 8 == 3:
                file_names = [
                    "movie_file.mkv",
                    "series_episode.mp4",
                    "documentary.avi",
                    "music_album.zip",
                    "software_package.tar.gz"
                ]
                file_name = file_names[activity_count % len(file_names)]
                file_size = 500 + (activity_count % 1000)  # 500-1500 MB
                target_speed = 10.0 + (activity_count % 15)  # 10-25 MB/s
                
                download_result = self.simulate_file_download(file_name, file_size, target_speed)
                
                # Upload egging log if we have enough entries
                if len(self.egging_entries) >= 3:
                    await self.upload_egging_log()
            
            # Wait before next activity
            await asyncio.sleep(2.5)
        
        # Upload any remaining entries
        if self.egging_entries:
            await self.upload_egging_log()
        
        logger.info(f"🏁 Client activity simulation completed")
        logger.info(f"   📊 Total activities: {activity_count}")
        logger.info(f"   💪 Total power contributed: {self.total_power_contributed:.4f}")
        logger.info(f"   🥚 Total eggs used: {self.total_eggs_used:.4f}")

# Test function
async def test_egging_client():
    """Test the egging client functionality"""
    print("🧪 Testing Egging Client")
    print("=" * 50)
    
    # Initialize client
    client = EggingClient(server_url="http://localhost:8084")
    
    # Test 1: Get server status
    print("\n📊 Test 1: Getting server status")
    status = await client.get_server_status()
    if status.get('success'):
        print(f"✅ Server status retrieved")
        print(f"   Server power pool: {status['egging_system']['server_power_pool']['available_for_distribution']:.4f}")
        print(f"   Active clients: {status['server_stats']['active_clients']}")
    else:
        print(f"⚠️ Server may not be running: {status.get('error', 'Unknown error')}")
    
    # Test 2: Bandwidth reporting
    print("\n📡 Test 2: Reporting bandwidth")
    bandwidth_result = await client.report_bandwidth(15.5, 22.3)
    if bandwidth_result.get('success'):
        print(f"✅ Bandwidth reported successfully")
        print(f"   VPS allocation: {bandwidth_result['vps_allocation']['total_allocation']:.6f}")
    else:
        print(f"⚠️ Bandwidth reporting failed: {bandwidth_result.get('error', 'Unknown error')}")
    
    # Test 3: File download simulation
    print("\n📥 Test 3: File download simulation")
    download_result = client.simulate_file_download(
        "test_movie.mkv",
        850.0,  # 850 MB
        18.5    # 18.5 MB/s target
    )
    
    if download_result['success']:
        print(f"✅ Download simulation completed")
        print(f"   Average speed: {download_result['average_speed']:.2f} MB/s")
        print(f"   Power contributed: {download_result['power_contributed']:.4f}")
    
    # Test 4: Egging log upload
    print("\n📤 Test 4: Egging log upload")
    upload_result = await client.upload_egging_log()
    if upload_result.get('success'):
        print(f"✅ Egging log uploaded")
        print(f"   Entries processed: {upload_result['processed_entries']}")
        print(f"   Server recycled: {upload_result['redistribution']['server_recycled']:.4f}")
    else:
        print(f"⚠️ Egging log upload failed: {upload_result.get('error', 'Unknown error')}")
    
    # Show final client status
    client_status = client.get_client_status()
    print(f"\n📋 Final Client Status:")
    print(f"   Client ID: {client_status['client_id']}")
    print(f"   Total downloads: {client_status['bandwidth_stats']['total_downloads']}")
    print(f"   Total power contributed: {client_status['egging_stats']['total_power_contributed']:.4f}")
    print(f"   Current VPS allocation: {client_status['vps_allocation']['total_allocation']:.6f} MB/s")
    
    print(f"\n🎉 Egging Client Test Complete!")

if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == 'simulate':
        # Run simulation
        duration = int(sys.argv[2]) if len(sys.argv) > 2 else 60
        client = EggingClient()
        asyncio.run(client.simulate_client_activity(duration))
    else:
        # Run test
        asyncio.run(test_egging_client())