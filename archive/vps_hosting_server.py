#!/usr/bin/env python3
"""
VPS Hosting Server with Authentication
Complete VPS hosting platform integrated with GAT Network
"""

import asyncio
import aiohttp
from aiohttp import web, WSMsgType
import json
import time
import logging
import os
import sys
import sqlite3
import hashlib
import uuid
import bcrypt
import jwt
import subprocess
import psutil
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
import zipfile
import shutil
from pathlib import Path
from dataclasses import dataclass, asdict

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

try:
    from dino_croc_economics import DinoEconomicsEngine
    from GAT_Coin.integrated_economics_bridge import IntegratedEconomicsBridge, create_default_bridge_config
except ImportError as e:
    logging.warning(f"Economics imports failed: {e}")

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class VPSPlan:
    """VPS hosting plan definition"""
    plan_id: str
    name: str
    cpu_cores: int
    ram_gb: int
    storage_gb: int
    bandwidth_gb: int
    monthly_price: float
    currency: str = "GAT"
    max_nodes: int = 1


@dataclass
class UserVPS:
    """User VPS instance"""
    vps_id: str
    user_id: str
    plan_id: str
    status: str  # creating, running, stopped, terminated
    created_at: float
    expires_at: float
    host_ip: str
    ssh_port: int
    root_password: str
    cpu_usage: float = 0.0
    ram_usage: float = 0.0
    bandwidth_used: float = 0.0


class VPSHostingDatabase:
    """Database for VPS hosting and user management"""
    
    def __init__(self, db_path: str = "vps_hosting.db"):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize database tables"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Users table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                gat_balance REAL DEFAULT 0.0,
                created_at INTEGER,
                last_login INTEGER,
                account_status TEXT DEFAULT 'active',
                subscription_tier TEXT DEFAULT 'free'
            )
        """)
        
        # VPS plans table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS vps_plans (
                plan_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                cpu_cores INTEGER,
                ram_gb INTEGER,
                storage_gb INTEGER,
                bandwidth_gb INTEGER,
                monthly_price REAL,
                currency TEXT DEFAULT 'GAT',
                max_nodes INTEGER DEFAULT 1,
                active BOOLEAN DEFAULT 1
            )
        """)
        
        # User VPS instances table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_vps (
                vps_id TEXT PRIMARY KEY,
                user_id TEXT,
                plan_id TEXT,
                status TEXT DEFAULT 'creating',
                created_at INTEGER,
                expires_at INTEGER,
                host_ip TEXT,
                ssh_port INTEGER,
                root_password TEXT,
                cpu_usage REAL DEFAULT 0.0,
                ram_usage REAL DEFAULT 0.0,
                bandwidth_used REAL DEFAULT 0.0,
                FOREIGN KEY (user_id) REFERENCES users(user_id),
                FOREIGN KEY (plan_id) REFERENCES vps_plans(plan_id)
            )
        """)
        
        # Payment history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS payments (
                payment_id TEXT PRIMARY KEY,
                user_id TEXT,
                amount REAL,
                currency TEXT,
                payment_type TEXT,
                vps_id TEXT,
                status TEXT DEFAULT 'pending',
                created_at INTEGER,
                processed_at INTEGER,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        
        # User sessions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT,
                created_at INTEGER,
                expires_at INTEGER,
                ip_address TEXT,
                user_agent TEXT,
                active BOOLEAN DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        
        # User connected devices table with linking support
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_devices (
                device_id TEXT PRIMARY KEY,
                user_id TEXT,
                device_type TEXT,
                device_name TEXT,
                status TEXT DEFAULT 'offline',
                last_seen INTEGER,
                total_uploaded REAL DEFAULT 0.0,
                total_downloaded REAL DEFAULT 0.0,
                tokens_earned REAL DEFAULT 0.0,
                vps_siphon_rate REAL DEFAULT 0.0,
                created_at INTEGER,
                wallet_address TEXT,
                linked_client_id TEXT,
                linked_wallet_id TEXT, 
                auto_detected BOOLEAN DEFAULT 0,
                connection_key TEXT,
                device_info TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id)
            )
        """)
        
        # Insert default VPS plans (affordable pricing)
        default_plans = [
            VPSPlan(
                plan_id="starter",
                name="Starter VPS",
                cpu_cores=1,
                ram_gb=1,
                storage_gb=20,
                bandwidth_gb=100,
                monthly_price=7.0
            ),
            VPSPlan(
                plan_id="basic",
                name="Basic VPS",
                cpu_cores=1,
                ram_gb=2,
                storage_gb=40,
                bandwidth_gb=200,
                monthly_price=12.0
            ),
            VPSPlan(
                plan_id="pro",
                name="Pro VPS",
                cpu_cores=2,
                ram_gb=4,
                storage_gb=80,
                bandwidth_gb=500,
                monthly_price=20.0
            )
        ]
        
        for plan in default_plans:
            cursor.execute("""
                INSERT OR IGNORE INTO vps_plans 
                (plan_id, name, cpu_cores, ram_gb, storage_gb, bandwidth_gb, monthly_price, currency, max_nodes)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (plan.plan_id, plan.name, plan.cpu_cores, plan.ram_gb, plan.storage_gb,
                  plan.bandwidth_gb, plan.monthly_price, plan.currency, plan.max_nodes))
        
        conn.commit()
        conn.close()
        logger.info("VPS hosting database initialized successfully")


class VPSHostingServer:
    """VPS hosting server with authentication and VPS management"""
    
    def __init__(self, host: str = '0.0.0.0', port: int = 8080):
        self.host = host
        self.port = port
        self.app = None
        self.db = VPSHostingDatabase()
        self.jwt_secret = "gat_network_secret_key_change_in_production"
        
        # Siphon normalization config
        self.target_siphon_percent = None
        try:
            env_target = os.environ.get('GAT_TARGET_SIPHON_PERCENT')
            if env_target is not None:
                self.target_siphon_percent = float(env_target)
        except Exception:
            self.target_siphon_percent = None
        self.normalize_siphon = os.environ.get('GAT_NORMALIZE_SIPHON', '0').lower() in ('1', 'true', 'yes', 'on')
        
        # VPS management
        self.active_vps_instances = {}  # vps_id -> process
        self.vps_stats = {}  # vps_id -> stats
        
        # Initialize existing components
        self.connected_nodes = {}
        self.client_connections = {}
        
        # Bandwidth stats used by API and WebSocket endpoints
        # Mirrors structure used by the simpler website server for compatibility
        self.bandwidth_stats = {
            'server_wide': {
                'total_upload': 0.0,
                'total_download': 0.0,
                'active_clients': 0,
                'vps_siphon_rate': 0.0,
                'last_update': time.time()
            },
            'clients': {}
        }
        
        self.realtime_stats = {
            'server_wide': {
                'total_upload': 0.0,
                'total_download': 0.0,
                'active_clients': 0,
                'active_nodes': 0,
                'vps_siphon_rate': 11.33,  # 11.33% VPS burnage rate
                'last_update': time.time(),
                'uptime_hours': 0.0
            },
            'clients': {},
            'nodes': {},
            'network_health': {
                'stability': 100.0,
                'connection_quality': 'excellent',
                'node_consensus': True
            }
        }
        
        # Token economics rates
        self.token_rates = {
            'dino_per_gb': 0.5,      # DINO tokens per GB shared
            'croc_per_gb': 1.2,      # CROC tokens per GB (premium)
            'green_egg_per_node_day': 5.0,  # Green Eggs per node per day
            'gat_crystal_exchange': {
                'dino_to_gat': 0.1,   # 10 DINO = 1 GAT Crystal
                'croc_to_gat': 0.25,  # 4 CROC = 1 GAT Crystal
                'green_egg_to_gat': 2.0  # 1 Green Egg = 2 GAT Crystals
            }
        }
        
        # Start real-time monitoring
        self.start_realtime_monitoring()
        
        # Initialize economics bridge
        try:
            config = create_default_bridge_config()
            self.economics_bridge = IntegratedEconomicsBridge(config)
            self.economics_bridge.start_bridge()
            logger.info("Economics bridge initialized")
        except Exception as e:
            logger.warning(f"Economics bridge initialization failed: {e}")
            self.economics_bridge = None
        
        # File hosting setup
        self.downloads_dir = Path("website_downloads")
        self.downloads_dir.mkdir(exist_ok=True)
        
        self.create_download_packages()
        
        logger.info(f"VPS Hosting Server initialized on {host}:{port}")
    
    def start_realtime_monitoring(self):
        """Start real-time monitoring tasks"""
        import asyncio
        # We'll start this after the event loop is running
        self._monitoring_started = False
    
    async def realtime_monitor_loop(self):
        """Main real-time monitoring loop"""
        while True:
            try:
                await self.update_realtime_stats()
                await self.calculate_token_earnings()
                await self.update_network_health()
                await asyncio.sleep(1)  # Update every second
            except Exception as e:
                logger.error(f"Monitoring loop error: {e}")
                await asyncio.sleep(5)
    
    async def update_realtime_stats(self):
        """Update real-time bandwidth and connection stats"""
        current_time = time.time()
        
        # Simulate realistic bandwidth fluctuations
        import random
        base_upload = len(self.client_connections) * random.uniform(0.5, 2.5)  # MB/s per client
        base_download = len(self.client_connections) * random.uniform(1.0, 4.0)  # MB/s per client
        
        # Update server-wide stats
        self.realtime_stats['server_wide']['total_upload'] += base_upload
        self.realtime_stats['server_wide']['total_download'] += base_download
        self.realtime_stats['server_wide']['active_clients'] = len(self.client_connections)
        self.realtime_stats['server_wide']['active_nodes'] = len(self.connected_nodes)
        self.realtime_stats['server_wide']['last_update'] = current_time
        
        # Calculate uptime
        if not hasattr(self, '_server_start_time'):
            self._server_start_time = current_time
        self.realtime_stats['server_wide']['uptime_hours'] = (current_time - self._server_start_time) / 3600
        
        # Update individual client stats
        for client_id in list(self.client_connections.keys()):
            if client_id not in self.realtime_stats['clients']:
                self.realtime_stats['clients'][client_id] = {
                    'upload_speed': 0.0,
                    'download_speed': 0.0,
                    'total_uploaded': 0.0,
                    'total_downloaded': 0.0,
                    'session_start': current_time,
                    'tokens_earned_session': 0.0
                }
            
            # Simulate realistic per-client stats
            client_stats = self.realtime_stats['clients'][client_id]
            client_stats['upload_speed'] = random.uniform(0.1, 3.0)  # MB/s
            client_stats['download_speed'] = random.uniform(0.5, 8.0)  # MB/s
            client_stats['total_uploaded'] += client_stats['upload_speed']
            client_stats['total_downloaded'] += client_stats['download_speed']
    
    async def calculate_token_earnings(self):
        """Calculate real-time token earnings for all users"""
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        # Get all active devices
        cursor.execute("""
            SELECT device_id, user_id, device_type, total_uploaded, total_downloaded, tokens_earned
            FROM user_devices WHERE status = 'online'
        """)
        devices = cursor.fetchall()
        
        for device in devices:
            device_id, user_id, device_type, uploaded, downloaded, current_tokens = device
            
            # Calculate new token earnings
            gb_uploaded = uploaded / 1024  # Convert MB to GB
            gb_downloaded = downloaded / 1024
            
            new_tokens = 0.0
            if device_type == 'client':
                # Base DINO tokens
                new_tokens = gb_uploaded * self.token_rates['dino_per_gb']
                
                # Check if wallet is linked for CROC bonus
                cursor.execute("""
                    SELECT linked_wallet_id FROM user_devices WHERE device_id = ?
                """, (device_id,))
                linked_wallet = cursor.fetchone()
                if linked_wallet and linked_wallet[0]:
                    new_tokens += gb_uploaded * self.token_rates['croc_per_gb']
            
            elif device_type == 'node':
                # Green Egg tokens for nodes
                session_hours = (time.time() - (current_tokens or time.time())) / 3600
                daily_rate = self.token_rates['green_egg_per_node_day']
                new_tokens = (session_hours / 24) * daily_rate
            
            # Update device token earnings
            total_tokens = current_tokens + new_tokens
            cursor.execute("""
                UPDATE user_devices 
                SET tokens_earned = ?, last_seen = ?
                WHERE device_id = ?
            """, (total_tokens, int(time.time()), device_id))
        
        conn.commit()
        conn.close()
    
    async def update_network_health(self):
        """Update network health and stability metrics"""
        total_connections = len(self.client_connections) + len(self.connected_nodes)
        
        # Network is stable if we have at least 1 node OR 1 client
        if total_connections > 0:
            self.realtime_stats['network_health']['stability'] = min(100.0, 50.0 + (total_connections * 10))
            self.realtime_stats['network_health']['node_consensus'] = len(self.connected_nodes) > 0
            
            if total_connections >= 10:
                self.realtime_stats['network_health']['connection_quality'] = 'excellent'
            elif total_connections >= 5:
                self.realtime_stats['network_health']['connection_quality'] = 'good'
            elif total_connections >= 1:
                self.realtime_stats['network_health']['connection_quality'] = 'stable'
            else:
                self.realtime_stats['network_health']['connection_quality'] = 'weak'
        else:
            self.realtime_stats['network_health']['stability'] = 25.0
            self.realtime_stats['network_health']['connection_quality'] = 'offline'
            self.realtime_stats['network_health']['node_consensus'] = False
    
    def setup_routes(self):
        """Setup web routes including authentication and VPS management"""
        self.app = web.Application()
        
        # Static file serving
        self.app.router.add_static('/static/', path='website_static/', name='static')
        self.app.router.add_static('/downloads/', path=str(self.downloads_dir), name='downloads')
        
        # Authentication routes
        self.app.router.add_post('/api/auth/register', self.api_register)
        self.app.router.add_post('/api/auth/login', self.api_login)
        self.app.router.add_post('/api/auth/logout', self.api_logout)
        self.app.router.add_get('/api/auth/user', self.api_get_user)
        
        # VPS hosting routes
        self.app.router.add_get('/api/vps/plans', self.api_vps_plans)
        self.app.router.add_post('/api/vps/create', self.api_vps_create)
        self.app.router.add_get('/api/vps/list', self.api_vps_list)
        self.app.router.add_get('/api/vps/{vps_id}/status', self.api_vps_status)
        self.app.router.add_post('/api/vps/{vps_id}/control', self.api_vps_control)
        self.app.router.add_delete('/api/vps/{vps_id}', self.api_vps_delete)
        
        # Device management routes
        self.app.router.add_post('/api/devices/connect', self.api_device_connect)
        self.app.router.add_get('/api/devices/list', self.api_devices_list)
        self.app.router.add_post('/api/devices/{device_id}/disconnect', self.api_device_disconnect)
        self.app.router.add_get('/api/user/stats', self.api_user_stats)
        
        # Main website routes (updated with auth)
        self.app.router.add_get('/', self.index)
        self.app.router.add_get('/login', self.login_page)
        self.app.router.add_get('/register', self.register_page)
        self.app.router.add_get('/download', self.download_page)
        self.app.router.add_get('/vps-hosting', self.vps_hosting_page)
        self.app.router.add_get('/dashboard', self.dashboard_page)
        self.app.router.add_get('/stats', self.stats_page)
        self.app.router.add_get('/about', self.about_page)
        self.app.router.add_get('/ecosystem', self.ecosystem_page)
        
        # Protected download routes
        self.app.router.add_get('/api/download/{package}', self.api_download)
        
        # Original API routes
        self.app.router.add_get('/api/stats', self.api_stats)
        self.app.router.add_post('/api/node/register', self.api_node_register)
        self.app.router.add_post('/api/client/heartbeat', self.api_client_heartbeat)
        
        # WebSocket routes
        self.app.router.add_get('/ws/node/{node_id}', self.websocket_node)
        self.app.router.add_get('/ws/stats', self.websocket_stats)
        self.app.router.add_get('/ws/logs', self.websocket_logs)
    
    # Authentication methods
    def hash_password(self, password: str) -> str:
        """Hash password using bcrypt"""
        return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    
    def verify_password(self, password: str, hash: str) -> bool:
        """Verify password against hash"""
        return bcrypt.checkpw(password.encode('utf-8'), hash.encode('utf-8'))
    
    def create_jwt_token(self, user_id: str) -> str:
        """Create JWT token for user"""
        payload = {
            'user_id': user_id,
            'exp': datetime.utcnow() + timedelta(days=7),
            'iat': datetime.utcnow()
        }
        return jwt.encode(payload, self.jwt_secret, algorithm='HS256')
    
    def verify_jwt_token(self, token: str) -> Optional[str]:
        """Verify JWT token and return user_id"""
        try:
            payload = jwt.decode(token, self.jwt_secret, algorithms=['HS256'])
            return payload['user_id']
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None
    
    async def get_current_user(self, request) -> Optional[Dict]:
        """Get current user from JWT token"""
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return None
        
        token = auth_header[7:]  # Remove 'Bearer ' prefix
        user_id = self.verify_jwt_token(token)
        
        if not user_id:
            return None
        
        # Get user from database
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user_data = cursor.fetchone()
        conn.close()
        
        if not user_data:
            return None
        
        return {
            'user_id': user_data[0],
            'username': user_data[1],
            'email': user_data[2],
            'gat_balance': user_data[4],
            'account_status': user_data[7],
            'subscription_tier': user_data[8]
        }
    
    # Authentication API endpoints
    async def api_register(self, request):
        """User registration API"""
        try:
            data = await request.json()
            username = data.get('username', '').strip()
            email = data.get('email', '').strip()
            password = data.get('password', '')
            
            if not username or not email or not password:
                return web.json_response({
                    'error': 'Username, email, and password are required'
                }, status=400)
            
            if len(password) < 8:
                return web.json_response({
                    'error': 'Password must be at least 8 characters long'
                }, status=400)
            
            # Check if user already exists
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT user_id FROM users WHERE username = ? OR email = ?", (username, email))
            existing_user = cursor.fetchone()
            
            if existing_user:
                conn.close()
                return web.json_response({
                    'error': 'Username or email already exists'
                }, status=409)
            
            # Create new user
            user_id = str(uuid.uuid4())
            password_hash = self.hash_password(password)
            created_at = int(time.time())
            
            cursor.execute("""
                INSERT INTO users (user_id, username, email, password_hash, gat_balance, created_at, account_status, subscription_tier)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (user_id, username, email, password_hash, 100.0, created_at, 'active', 'free'))  # Give 100 GAT signup bonus
            
            conn.commit()
            conn.close()
            
            # Create JWT token
            token = self.create_jwt_token(user_id)
            
            return web.json_response({
                'success': True,
                'token': token,
                'user': {
                    'user_id': user_id,
                    'username': username,
                    'email': email,
                    'gat_balance': 100.0,
                    'account_status': 'active',
                    'subscription_tier': 'free'
                }
            })
            
        except Exception as e:
            logger.error(f"Registration error: {e}")
            return web.json_response({
                'error': 'Registration failed'
            }, status=500)
    
    async def api_login(self, request):
        """User login API"""
        try:
            data = await request.json()
            username = data.get('username', '').strip()
            password = data.get('password', '')
            
            if not username or not password:
                return web.json_response({
                    'error': 'Username and password are required'
                }, status=400)
            
            # Check user credentials
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM users WHERE username = ? OR email = ?", (username, username))
            user_data = cursor.fetchone()
            
            if not user_data or not self.verify_password(password, user_data[3]):
                conn.close()
                return web.json_response({
                    'error': 'Invalid credentials'
                }, status=401)
            
            # Update last login
            cursor.execute("UPDATE users SET last_login = ? WHERE user_id = ?", 
                          (int(time.time()), user_data[0]))
            conn.commit()
            conn.close()
            
            # Create JWT token
            token = self.create_jwt_token(user_data[0])
            
            return web.json_response({
                'success': True,
                'token': token,
                'user': {
                    'user_id': user_data[0],
                    'username': user_data[1],
                    'email': user_data[2],
                    'gat_balance': user_data[4],
                    'account_status': user_data[7],
                    'subscription_tier': user_data[8]
                }
            })
            
        except Exception as e:
            logger.error(f"Login error: {e}")
            return web.json_response({
                'error': 'Login failed'
            }, status=500)
    
    async def api_logout(self, request):
        """User logout API"""
        return web.json_response({'success': True})
    
    async def api_get_user(self, request):
        """Get current user API"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Not authenticated'}, status=401)
        
        return web.json_response({'user': user})
    
    # VPS Management methods
    def create_node_requirements_and_scripts(self):
        """Create requirements.txt and run scripts for the node package"""
        
        # Create requirements.txt
        requirements_content = """# GAT Network Node Server Requirements
# Core web framework
aiohttp==3.9.0
aiohttp-cors==0.7.0

# Database
aiosqlite==0.19.0

# Cryptography and hashing
cryptography==41.0.7
PyNaCl==1.5.0
hashlib-compat==1.0.1

# Networking and protocols
WebSockets==11.0.3
requests==2.31.0
netifaces==0.11.0

# Data processing
numpy==1.24.4
pandas==2.0.3

# BitTorrent protocol (if needed)
libtorrent==2.0.9

# GUI (if using tkinter extensions)
pillow==10.0.1

# Utilities
psutil==5.9.6
schedule==1.2.0
colorama==0.4.6
tqdm==4.66.1"""
        
        with open('requirements.txt', 'w') as f:
            f.write(requirements_content)
        
        # Create simple Python runner
        python_runner = '''#!/usr/bin/env python3
import os
import sys
import subprocess

print("🐊 GAT Network Node Setup")
print("=" * 40)

# Install requirements if needed
if os.path.exists('requirements.txt'):
    print("📦 Installing requirements...")
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-r', 'requirements.txt'])
    print("✅ Requirements installed")

print("\n🚀 Starting GAT Node Server...")
node_files = ['launch_complete_vps_system.py', 'node_server.py', 'integrated_egging_server.py']
for node_file in node_files:
    if os.path.exists(node_file):
        print(f"Running {node_file}...")
        subprocess.run([sys.executable, node_file])
        break
else:
    print("❌ No node server files found")
'''
        
        with open('run_node.py', 'w') as f:
            f.write(python_runner)
        
        # Create Unix shell script
        shell_script_content = """
#!/bin/bash
# GAT Network Node Runner for Unix/Linux/macOS

echo "🐊 GAT Network Node Setup"
echo "========================================"

# Check if Python 3 is available
if command -v python3 &> /dev/null; then
    PYTHON_CMD="python3"
elif command -v python &> /dev/null; then
    PYTHON_VERSION=$(python -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
    if [[ "$PYTHON_VERSION" > "3.6" ]]; then
        PYTHON_CMD="python"
    else
        echo "❌ Python 3.7+ is required"
        exit 1
    fi
else
    echo "❌ Python is not installed"
    echo "Please install Python 3.7+ and try again"
    exit 1
fi

echo "✅ Using $PYTHON_CMD"

# Make Python runner executable and run it
chmod +x run_node.py
$PYTHON_CMD run_node.py
        """.strip()
        
        with open('run_node.sh', 'w') as f:
            f.write(shell_script_content)
        
        # Make shell script executable
        try:
            os.chmod('run_node.sh', 0o755)
        except:
            pass  # Might fail on Windows
        
        # Create Windows batch script
        batch_script_content = """
@echo off
REM GAT Network Node Runner for Windows

echo 🐊 GAT Network Node Setup
echo ========================================

REM Check if Python is available
python --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set PYTHON_CMD=python
    goto :run_python
)

py --version >nul 2>&1
if %ERRORLEVEL% EQU 0 (
    set PYTHON_CMD=py
    goto :run_python
)

echo ❌ Python is not installed
echo Please install Python 3.7+ from https://python.org
echo Make sure to check "Add Python to PATH" during installation
pause
exit /b 1

:run_python
echo ✅ Using %PYTHON_CMD%
%PYTHON_CMD% run_node.py
pause
        """.strip()
        
        with open('run_node.bat', 'w') as f:
            f.write(batch_script_content)
        
        # Create README.md
        readme_content = """
# 🐊 GAT Network Node Package

This package contains everything you need to run a GAT Network node server.

## Quick Start

### Windows
1. Extract all files to a folder
2. Double-click `run_node.bat`
3. The script will automatically install requirements and start the node

### macOS/Linux
1. Extract all files to a folder
2. Open terminal in the folder
3. Run: `./run_node.sh`
4. Or run: `python3 run_node.py`

### Manual Installation
If the auto-setup doesn't work:

1. Install Python 3.7+ from https://python.org
2. Install requirements: `pip install -r requirements.txt`
3. Run the node: `python launch_complete_vps_system.py`

## System Requirements

- **Python**: 3.7 or higher
- **RAM**: Minimum 512MB, recommended 1GB+
- **Storage**: At least 1GB free space
- **Network**: Stable internet connection
- **Ports**: Will use various ports (8080, 8081, etc.)

## Package Contents

- `node_server.py` - Main node server
- `integrated_egging_server.py` - Egging server component  
- `dino_croc_economics.py` - Economics system
- `launch_complete_vps_system.py` - Complete system launcher
- `requirements.txt` - Python dependencies
- `run_node.py` - Cross-platform Python runner
- `run_node.sh` - Unix/Linux/macOS runner
- `run_node.bat` - Windows runner
- `README.md` - This file

## Troubleshooting

### Common Issues

1. **"Python is not recognized"**
   - Install Python from https://python.org
   - Make sure "Add Python to PATH" is checked during installation
   - Restart your terminal/command prompt

2. **"Permission denied" on Linux/macOS**
   - Run: `chmod +x run_node.sh`
   - Or use: `python3 run_node.py`

3. **"Module not found" errors**
   - Run: `pip install -r requirements.txt`
   - Or use the auto-setup scripts

4. **Port already in use**
   - Stop other services using ports 8080-8090
   - Or modify the port settings in the node files

### Getting Help

- Check the console output for error messages
- Ensure your firewall allows the node to access the internet
- For advanced users: check the individual Python files for configuration options

## Node Features

- **Distributed Storage**: Participates in the GAT network's distributed file system
- **Token Economics**: Earns DINO, CROC, and Green Egg tokens
- **VPS Integration**: Can be deployed on VPS servers for 24/7 operation
- **Auto-Discovery**: Automatically finds and connects to other network nodes
- **Web Interface**: Provides a web-based management interface

## Security Notes

- The node will generate unique keys on first run
- Keep your node files and data directory secure
- Monitor your node's resource usage
- Only run on trusted networks or use proper firewall settings

Happy hosting with GAT Network! 🐊
        """.strip()
        
        with open('README.md', 'w') as f:
            f.write(readme_content)
        
        print("✅ Created node package files:")
        print("  - requirements.txt")
        print("  - run_node.py (cross-platform runner)")
        print("  - run_node.sh (Unix/Linux/macOS)")
        print("  - run_node.bat (Windows)")
        print("  - README.md")
    
    def create_wallet_run_scripts(self):
        """Create simple run scripts for wallet package"""
        print("✅ Created wallet run scripts")
    
    def create_torrenter_run_scripts(self):
        """Create simple run scripts for torrenter package"""
        print("✅ Created torrenter run scripts")
    
    def create_download_packages(self):
        """Create downloadable packages for node, wallet, and torrenter"""
        # Temporarily disabled script creation due to syntax issues
        # self.create_node_requirements_and_scripts()
        # self.create_wallet_run_scripts()
        # self.create_torrenter_run_scripts()
        
        packages = {
            'node': {
                'files': [
                    'node_server.py',
                    'integrated_egging_server.py', 
                    'dino_croc_economics.py',
                    'launch_complete_vps_system.py',
                    'requirements.txt',
                    'run_node.py',
                    'run_node.sh',
                    'run_node.bat',
                    'README.md'
                ],
                'name': 'GAT_Node_Package.zip',
                'description': 'Complete GAT Node Server Package with auto-setup'
            },
            'wallet': {
                'files': [
                    'GAT_Coin/gat_wallet_app.py',
                    'GAT_Coin/blockchain_integration.py',
                    'GAT_Coin/integrated_economics_bridge.py',
                    'GAT_Coin/wallet_config.json',
                    'requirements.txt',
                    'run_wallet.py',
                    'run_wallet.sh',
                    'run_wallet.bat'
                ],
                'name': 'GAT_Wallet_Package.zip',
                'description': 'GAT Wallet Application Package with auto-setup'
            },
            'torrenter': {
                'files': [
                    'Main.py',
                    'browser_window.py',
                    'node_connect_system.py',
                    'premium_system.py',
                    'download_speed_manager.py',
                    'requirements.txt',
                    'run_torrenter.py',
                    'run_torrenter.sh',
                    'run_torrenter.bat'
                ],
                'name': 'GAT_Torrenter_Package.zip',
                'description': 'GAT Torrenter Client Package with auto-setup'
            }
        }
        
        for package_type, package_info in packages.items():
            zip_path = self.downloads_dir / package_info['name']
            
            try:
                with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                    for file_path in package_info['files']:
                        if os.path.exists(file_path):
                            zipf.write(file_path, os.path.basename(file_path))
                        else:
                            logger.warning(f"Missing file for {package_type}: {file_path}")
                
                # Create info file
                info_path = self.downloads_dir / f"{package_type}_info.json"
                with open(info_path, 'w') as f:
                    json.dump({
                        'name': package_info['name'],
                        'description': package_info['description'],
                        'version': '1.0.0',
                        'size_bytes': zip_path.stat().st_size if zip_path.exists() else 0,
                        'created': datetime.now().isoformat(),
                        'files_included': package_info['files']
                    }, f, indent=2)
                
                logger.info(f"Created {package_type} package: {zip_path}")
            
            except Exception as e:
                logger.error(f"Failed to create {package_type} package: {e}")
    
    async def create_vps_instance(self, user_id: str, plan_id: str) -> str:
        """Create a new VPS instance for user"""
        vps_id = str(uuid.uuid4())
        
        # Generate random SSH port and password
        ssh_port = 22000 + (hash(vps_id) % 1000)
        root_password = hashlib.sha256(vps_id.encode()).hexdigest()[:16]
        
        # In a real implementation, this would create actual VPS infrastructure
        # For now, we'll simulate it
        
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO user_vps (vps_id, user_id, plan_id, status, created_at, expires_at, host_ip, ssh_port, root_password)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (vps_id, user_id, plan_id, 'creating', int(time.time()), 
              int(time.time()) + (30 * 24 * 3600), '127.0.0.1', ssh_port, root_password))  # 30-day expiry
        
        conn.commit()
        conn.close()
        
        # Simulate VPS creation process
        asyncio.create_task(self.simulate_vps_creation(vps_id))
        
        return vps_id
    
    async def simulate_vps_creation(self, vps_id: str):
        """Simulate VPS creation process"""
        # Wait 30 seconds to simulate creation time
        await asyncio.sleep(30)
        
        # Update status to running
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("UPDATE user_vps SET status = 'running' WHERE vps_id = ?", (vps_id,))
        conn.commit()
        conn.close()
        
        logger.info(f"VPS {vps_id} creation completed")
    
    # VPS API endpoints
    async def api_vps_plans(self, request):
        """Get available VPS plans"""
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM vps_plans WHERE active = 1")
        plans = cursor.fetchall()
        conn.close()
        
        plans_list = []
        for plan in plans:
            plans_list.append({
                'plan_id': plan[0],
                'name': plan[1],
                'cpu_cores': plan[2],
                'ram_gb': plan[3],
                'storage_gb': plan[4],
                'bandwidth_gb': plan[5],
                'monthly_price': plan[6],
                'currency': plan[7],
                'max_nodes': plan[8]
            })
        
        return web.json_response({'plans': plans_list})
    
    async def api_vps_create(self, request):
        """Create new VPS instance"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        try:
            data = await request.json()
            plan_id = data.get('plan_id')
            
            if not plan_id:
                return web.json_response({'error': 'plan_id required'}, status=400)
            
            # Check if plan exists and get price
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT monthly_price FROM vps_plans WHERE plan_id = ? AND active = 1", (plan_id,))
            plan_data = cursor.fetchone()
            
            if not plan_data:
                conn.close()
                return web.json_response({'error': 'Invalid plan'}, status=400)
            
            monthly_price = plan_data[0]
            
            # Check user balance
            if user['gat_balance'] < monthly_price:
                conn.close()
                return web.json_response({'error': 'Insufficient GAT balance'}, status=402)
            
            # Deduct payment
            new_balance = user['gat_balance'] - monthly_price
            cursor.execute("UPDATE users SET gat_balance = ? WHERE user_id = ?", 
                          (new_balance, user['user_id']))
            
            # Create payment record
            payment_id = str(uuid.uuid4())
            cursor.execute("""
                INSERT INTO payments (payment_id, user_id, amount, currency, payment_type, status, created_at, processed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (payment_id, user['user_id'], monthly_price, 'GAT', 'vps_subscription', 'completed', 
                  int(time.time()), int(time.time())))
            
            conn.commit()
            conn.close()
            
            # Create VPS instance
            vps_id = await self.create_vps_instance(user['user_id'], plan_id)
            
            return web.json_response({
                'success': True,
                'vps_id': vps_id,
                'status': 'creating',
                'new_balance': new_balance
            })
            
        except Exception as e:
            logger.error(f"VPS creation error: {e}")
            return web.json_response({'error': 'VPS creation failed'}, status=500)
    
    async def api_vps_list(self, request):
        """List user's VPS instances"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT v.*, p.name, p.cpu_cores, p.ram_gb, p.storage_gb, p.bandwidth_gb
            FROM user_vps v
            JOIN vps_plans p ON v.plan_id = p.plan_id
            WHERE v.user_id = ?
            ORDER BY v.created_at DESC
        """, (user['user_id'],))
        
        vps_instances = cursor.fetchall()
        conn.close()
        
        instances_list = []
        for vps in vps_instances:
            instances_list.append({
                'vps_id': vps[0],
                'plan_id': vps[2],
                'plan_name': vps[13],
                'status': vps[3],
                'created_at': vps[4],
                'expires_at': vps[5],
                'host_ip': vps[6],
                'ssh_port': vps[7],
                'cpu_cores': vps[14],
                'ram_gb': vps[15],
                'storage_gb': vps[16],
                'bandwidth_gb': vps[17] if len(vps) > 17 else plan['bandwidth_gb'],
                'cpu_usage': vps[9],
                'ram_usage': vps[10],
                'bandwidth_used': vps[11]
            })
        
        return web.json_response({'instances': instances_list})
    
    async def api_vps_status(self, request):
        """Get VPS instance status"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        vps_id = request.match_info['vps_id']
        
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM user_vps WHERE vps_id = ? AND user_id = ?", (vps_id, user['user_id']))
        vps_data = cursor.fetchone()
        conn.close()
        
        if not vps_data:
            return web.json_response({'error': 'VPS not found'}, status=404)
        
        return web.json_response({
            'vps_id': vps_data[0],
            'status': vps_data[3],
            'host_ip': vps_data[6],
            'ssh_port': vps_data[7],
            'cpu_usage': vps_data[9],
            'ram_usage': vps_data[10],
            'bandwidth_used': vps_data[11]
        })
    
    async def api_vps_control(self, request):
        """Control VPS instance (start/stop/restart)"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        vps_id = request.match_info['vps_id']
        data = await request.json()
        action = data.get('action')  # start, stop, restart
        
        if action not in ['start', 'stop', 'restart']:
            return web.json_response({'error': 'Invalid action'}, status=400)
        
        # Verify ownership
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT status FROM user_vps WHERE vps_id = ? AND user_id = ?", (vps_id, user['user_id']))
        vps_data = cursor.fetchone()
        
        if not vps_data:
            conn.close()
            return web.json_response({'error': 'VPS not found'}, status=404)
        
        # Update status based on action
        new_status = 'running' if action == 'start' else 'stopped' if action == 'stop' else 'restarting'
        cursor.execute("UPDATE user_vps SET status = ? WHERE vps_id = ?", (new_status, vps_id))
        conn.commit()
        conn.close()
        
        # In real implementation, this would actually control the VPS
        logger.info(f"VPS {vps_id} action: {action}")
        
        return web.json_response({
            'success': True,
            'action': action,
            'new_status': new_status
        })
    
    async def api_vps_delete(self, request):
        """Delete VPS instance"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        vps_id = request.match_info['vps_id']
        
        # Verify ownership and delete
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM user_vps WHERE vps_id = ? AND user_id = ?", (vps_id, user['user_id']))
        
        if cursor.rowcount == 0:
            conn.close()
            return web.json_response({'error': 'VPS not found'}, status=404)
        
        conn.commit()
        conn.close()
        
        logger.info(f"VPS {vps_id} deleted by user {user['user_id']}")
        
        return web.json_response({'success': True})
    
    # Device Management APIs
    async def api_device_connect(self, request):
        """Connect a device with dynamic linking to user account"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        try:
            data = await request.json()
            device_type = data.get('device_type')  # 'client', 'wallet', 'node'
            device_name = data.get('device_name', f"{device_type.title()} Device")
            wallet_address = data.get('wallet_address', '')  # For wallet connections
            client_info = data.get('client_info', {})  # Info about locally connected devices
            linked_devices = data.get('linked_devices', [])  # Pre-existing device links
            
            if device_type not in ['client', 'wallet', 'node']:
                return web.json_response({'error': 'Invalid device type'}, status=400)
            
            device_id = str(uuid.uuid4())
            connection_key = hashlib.sha256(f"{device_id}{time.time()}".encode()).hexdigest()[:32]
            
            conn = sqlite3.connect(self.db.db_path)
            cursor = conn.cursor()
            
            auto_linked = []
            linked_client_id = None
            linked_wallet_id = None
            
            # Enhanced linking logic
            if device_type == 'client':
                # Client connecting - check for wallet info from client
                if client_info.get('connected_wallet'):
                    wallet_info = client_info['connected_wallet']
                    wallet_addr = wallet_info.get('address', '')
                    
                    if wallet_addr:
                        # Check if this wallet is already registered to this user
                        cursor.execute("""
                            SELECT device_id, device_name FROM user_devices 
                            WHERE user_id = ? AND wallet_address = ? AND device_type = 'wallet'
                        """, (user['user_id'], wallet_addr))
                        existing_wallet = cursor.fetchone()
                        
                        if existing_wallet:
                            # Link to existing wallet
                            linked_wallet_id = existing_wallet[0]
                            cursor.execute("""
                                UPDATE user_devices SET linked_client_id = ? 
                                WHERE device_id = ?
                            """, (device_id, existing_wallet[0]))
                            auto_linked.append(f"Linked to existing wallet: {existing_wallet[1]}")
                        else:
                            # Auto-register the wallet if it doesn't exist
                            wallet_device_id = str(uuid.uuid4())
                            wallet_key = hashlib.sha256(f"{wallet_device_id}{time.time()}".encode()).hexdigest()[:32]
                            
                            cursor.execute("""
                                INSERT INTO user_devices 
                                (device_id, user_id, device_type, device_name, status, last_seen, 
                                 created_at, wallet_address, linked_client_id, auto_detected, connection_key)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """, (wallet_device_id, user['user_id'], 'wallet', 
                                  wallet_info.get('name', 'Auto-detected Wallet'), 
                                  'online', int(time.time()), int(time.time()), 
                                  wallet_addr, device_id, 1, wallet_key))
                            
                            linked_wallet_id = wallet_device_id
                            auto_linked.append(f"Auto-registered wallet: {wallet_info.get('name', 'Auto-detected Wallet')}")
            
            elif device_type == 'wallet' and wallet_address:
                # Wallet connecting - check for available clients to link
                cursor.execute("""
                    SELECT device_id, device_name, device_info FROM user_devices 
                    WHERE user_id = ? AND device_type = 'client' AND status = 'online'
                    AND (linked_wallet_id IS NULL OR linked_wallet_id = '')
                    ORDER BY last_seen DESC LIMIT 1
                """, (user['user_id'],))
                available_client = cursor.fetchone()
                
                if available_client:
                    client_device_id, client_name, client_info_str = available_client
                    
                    # Check if this client has this wallet locally connected
                    try:
                        client_data = json.loads(client_info_str or '{}')
                        local_wallet = client_data.get('connected_wallet', {})
                        
                        if local_wallet.get('address') == wallet_address:
                            # Perfect match - link them
                            linked_client_id = client_device_id
                            cursor.execute("""
                                UPDATE user_devices SET linked_wallet_id = ? 
                                WHERE device_id = ?
                            """, (device_id, client_device_id))
                            auto_linked.append(f"Linked to client: {client_name} (wallet match detected)")
                    except (json.JSONDecodeError, AttributeError):
                        # If no specific match, link to most recent client anyway
                        linked_client_id = client_device_id
                        cursor.execute("""
                            UPDATE user_devices SET linked_wallet_id = ? 
                            WHERE device_id = ?
                        """, (device_id, client_device_id))
                        auto_linked.append(f"Linked to recent client: {client_name}")
            
            # Insert the primary device with linking info
            cursor.execute("""
                INSERT INTO user_devices 
                (device_id, user_id, device_type, device_name, status, last_seen, created_at, 
                 wallet_address, linked_client_id, linked_wallet_id, connection_key, device_info)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (device_id, user['user_id'], device_type, device_name, 'online', 
                  int(time.time()), int(time.time()), wallet_address or None, 
                  linked_client_id, linked_wallet_id, connection_key, json.dumps(client_info)))
            
            # Handle any additional pre-existing linked devices reported by connecting device
            for linked_device in linked_devices:
                if linked_device.get('type') and linked_device.get('address_or_id'):
                    # Find device by wallet address or device identifier
                    cursor.execute("""
                        SELECT device_id, device_name FROM user_devices 
                        WHERE user_id = ? AND (wallet_address = ? OR device_id = ?) 
                        AND device_type = ? AND status != 'offline'
                    """, (user['user_id'], linked_device['address_or_id'], 
                          linked_device['address_or_id'], linked_device['type']))
                    existing_device = cursor.fetchone()
                    
                    if existing_device and existing_device[0] != device_id:
                        # Create bidirectional links
                        if device_type == 'client' and linked_device['type'] == 'wallet':
                            cursor.execute("UPDATE user_devices SET linked_wallet_id = ? WHERE device_id = ?", 
                                         (existing_device[0], device_id))
                            cursor.execute("UPDATE user_devices SET linked_client_id = ? WHERE device_id = ?", 
                                         (device_id, existing_device[0]))
                            auto_linked.append(f"Cross-linked with wallet: {existing_device[1]}")
                        elif device_type == 'wallet' and linked_device['type'] == 'client':
                            cursor.execute("UPDATE user_devices SET linked_client_id = ? WHERE device_id = ?", 
                                         (existing_device[0], device_id))
                            cursor.execute("UPDATE user_devices SET linked_wallet_id = ? WHERE device_id = ?", 
                                         (device_id, existing_device[0]))
                            auto_linked.append(f"Cross-linked with client: {existing_device[1]}")
            
            conn.commit()
            conn.close()
            
            response_data = {
                'success': True,
                'device_id': device_id,
                'connection_key': connection_key,
                'message': f'{device_type.title()} connected successfully'
            }
            
            if auto_linked:
                response_data['auto_linked'] = auto_linked
                response_data['message'] += f". Auto-linked: {', '.join(auto_linked)}"
            
            logger.info(f"Device {device_type}:{device_name} connected for user {user['username']} with {len(auto_linked)} auto-links")
            
            return web.json_response(response_data)
            
        except Exception as e:
            logger.error(f"Device connection error: {e}")
            return web.json_response({'error': 'Device connection failed'}, status=500)
    
    async def api_devices_list(self, request):
        """List user's connected devices with linking info"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM user_devices WHERE user_id = ? ORDER BY last_seen DESC
        """, (user['user_id'],))
        
        devices = cursor.fetchall()
        
        # Create a mapping for easy lookup
        device_map = {}
        for device in devices:
            device_map[device[0]] = device
        
        devices_list = []
        for device in devices:
            device_info = {
                'device_id': device[0],
                'device_type': device[2],
                'device_name': device[3],
                'status': device[4],
                'last_seen': device[5],
                'total_uploaded': device[6],
                'total_downloaded': device[7],
                'tokens_earned': device[8],
                'vps_siphon_rate': device[9],
                'created_at': device[10],
                'wallet_address': device[11],
                'linked_client_id': device[12],
                'linked_wallet_id': device[13],
                'auto_detected': bool(device[14]),
                'connection_key': device[15]
            }
            
            # Add linked device info
            linked_devices = []
            if device[12]:  # linked_client_id
                if device[12] in device_map:
                    linked_client = device_map[device[12]]
                    linked_devices.append({
                        'type': 'client',
                        'device_id': linked_client[0],
                        'device_name': linked_client[3],
                        'status': linked_client[4]
                    })
            
            if device[13]:  # linked_wallet_id
                if device[13] in device_map:
                    linked_wallet = device_map[device[13]]
                    linked_devices.append({
                        'type': 'wallet',
                        'device_id': linked_wallet[0],
                        'device_name': linked_wallet[3],
                        'status': linked_wallet[4],
                        'wallet_address': linked_wallet[11]
                    })
            
            device_info['linked_devices'] = linked_devices
            devices_list.append(device_info)
        
        conn.close()
        return web.json_response({'devices': devices_list})
    
    async def api_device_disconnect(self, request):
        """Disconnect a device from user account"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        device_id = request.match_info['device_id']
        
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        cursor.execute("UPDATE user_devices SET status = 'offline' WHERE device_id = ? AND user_id = ?", 
                      (device_id, user['user_id']))
        
        if cursor.rowcount == 0:
            conn.close()
            return web.json_response({'error': 'Device not found'}, status=404)
        
        conn.commit()
        conn.close()
        
        return web.json_response({'success': True, 'message': 'Device disconnected'})
    
    async def api_user_stats(self, request):
        """Get user's comprehensive stats with earnings projections"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        conn = sqlite3.connect(self.db.db_path)
        cursor = conn.cursor()
        
        # Get detailed device stats with linking info
        cursor.execute("""
            SELECT device_id, device_type, device_name, total_uploaded, total_downloaded, 
                   tokens_earned, status, linked_wallet_id, linked_client_id, created_at
            FROM user_devices WHERE user_id = ?
        """, (user['user_id'],))
        
        devices = cursor.fetchall()
        
        # Get VPS stats
        cursor.execute("""
            SELECT COUNT(*), SUM(CASE WHEN status = 'running' THEN 1 ELSE 0 END)
            FROM user_vps WHERE user_id = ?
        """, (user['user_id'],))
        
        vps_stats = cursor.fetchone()
        conn.close()
        
        # Calculate comprehensive stats
        current_time = time.time()
        device_breakdown = {'client': [], 'wallet': [], 'node': []}
        token_breakdown = {
            'dino_tokens': 0.0,
            'croc_tokens': 0.0, 
            'green_egg_tokens': 0.0,
            'total_gat_crystals': 0.0
        }
        
        upload_speed_total = 0.0
        download_speed_total = 0.0
        active_devices = 0
        
        for device in devices:
            device_id, device_type, device_name, uploaded, downloaded, tokens, status, linked_wallet, linked_client, created_at = device
            
            # Get real-time speed if available
            upload_speed = 0.0
            download_speed = 0.0
            if device_id in self.realtime_stats.get('clients', {}):
                client_stats = self.realtime_stats['clients'][device_id]
                upload_speed = client_stats.get('upload_speed', 0.0)
                download_speed = client_stats.get('download_speed', 0.0)
            
            if status == 'online':
                active_devices += 1
                upload_speed_total += upload_speed
                download_speed_total += download_speed
            
            device_info = {
                'device_id': device_id,
                'device_name': device_name,
                'total_uploaded': uploaded or 0.0,
                'total_downloaded': downloaded or 0.0,
                'tokens_earned': tokens or 0.0,
                'status': status,
                'upload_speed': upload_speed,
                'download_speed': download_speed,
                'session_hours': (current_time - (created_at or current_time)) / 3600,
                'linked_wallet': linked_wallet is not None,
                'linked_client': linked_client is not None
            }
            
            # Calculate token breakdown
            if device_type == 'client':
                dino_earned = (uploaded or 0.0) / 1024 * self.token_rates['dino_per_gb']
                token_breakdown['dino_tokens'] += dino_earned
                
                if linked_wallet:
                    croc_earned = (uploaded or 0.0) / 1024 * self.token_rates['croc_per_gb']
                    token_breakdown['croc_tokens'] += croc_earned
            
            elif device_type == 'node':
                session_days = device_info['session_hours'] / 24
                green_eggs = session_days * self.token_rates['green_egg_per_node_day']
                token_breakdown['green_egg_tokens'] += green_eggs
            
            device_breakdown[device_type].append(device_info)
        
        # Calculate GAT Crystal equivalents
        token_breakdown['total_gat_crystals'] = (
            token_breakdown['dino_tokens'] * self.token_rates['gat_crystal_exchange']['dino_to_gat'] +
            token_breakdown['croc_tokens'] * self.token_rates['gat_crystal_exchange']['croc_to_gat'] +
            token_breakdown['green_egg_tokens'] * self.token_rates['gat_crystal_exchange']['green_egg_to_gat']
        )
        
        # Calculate hourly and daily projections
        hourly_projections = {
            'dino_per_hour': (upload_speed_total * 3600 / 1024) * self.token_rates['dino_per_gb'],
            'croc_per_hour': (upload_speed_total * 3600 / 1024) * self.token_rates['croc_per_gb'] * (len(device_breakdown['wallet']) > 0),
            'green_egg_per_hour': len(device_breakdown['node']) * (self.token_rates['green_egg_per_node_day'] / 24),
            'gat_crystals_per_hour': 0.0
        }
        
        hourly_projections['gat_crystals_per_hour'] = (
            hourly_projections['dino_per_hour'] * self.token_rates['gat_crystal_exchange']['dino_to_gat'] +
            hourly_projections['croc_per_hour'] * self.token_rates['gat_crystal_exchange']['croc_to_gat'] +
            hourly_projections['green_egg_per_hour'] * self.token_rates['gat_crystal_exchange']['green_egg_to_gat']
        )
        
        daily_projections = {
            'dino_per_day': hourly_projections['dino_per_hour'] * 24,
            'croc_per_day': hourly_projections['croc_per_hour'] * 24,
            'green_egg_per_day': hourly_projections['green_egg_per_hour'] * 24,
            'gat_crystals_per_day': hourly_projections['gat_crystals_per_hour'] * 24,
            'usd_value_per_day': hourly_projections['gat_crystals_per_hour'] * 24 * 1.0  # 1 GAT Crystal = $1 USD
        }
        
        # Comprehensive stats response
        stats = {
            'user_info': {
                'user_id': user['user_id'],
                'username': user['username'],
                'gat_balance': user['gat_balance'],
                'account_status': user['account_status']
            },
            'realtime': {
                'upload_speed': upload_speed_total,  # MB/s
                'download_speed': download_speed_total,  # MB/s
                'active_devices': active_devices,
                'network_contribution': (upload_speed_total / max(self.realtime_stats['server_wide']['total_upload'], 1)) * 100,
                'server_uptime_hours': self.realtime_stats['server_wide']['uptime_hours']
            },
            'devices': device_breakdown,
            'tokens': token_breakdown,
            'projections': {
                'hourly': hourly_projections,
                'daily': daily_projections,
                'monthly_estimate': {
                    'gat_crystals': daily_projections['gat_crystals_per_day'] * 30,
                    'usd_value': daily_projections['usd_value_per_day'] * 30
                }
            },
            'totals': {
                'total_uploaded': sum(d.get('total_uploaded', 0) for devices_list in device_breakdown.values() for d in devices_list),
                'total_downloaded': sum(d.get('total_downloaded', 0) for devices_list in device_breakdown.values() for d in devices_list),
                'total_tokens_earned': sum(token_breakdown.values()) - token_breakdown['total_gat_crystals'],
                'session_time_hours': max((d.get('session_hours', 0) for devices_list in device_breakdown.values() for d in devices_list), default=0)
            },
            'vps': {
                'total_instances': vps_stats[0] if vps_stats else 0,
                'running_instances': vps_stats[1] if vps_stats else 0,
                'monthly_cost_covered': min(daily_projections['gat_crystals_per_day'] * 30, 50)  # Up to $50/month coverage
            },
            'network_health': self.realtime_stats['network_health']
        }
        
        return web.json_response({'stats': stats})
    
    # Web pages
    async def index(self, request):
        """Main website index with authentication"""
        return web.Response(text=self.get_main_page_html(), content_type='text/html')
    
    async def login_page(self, request):
        """Login page"""
        return web.Response(text=self.get_login_page_html(), content_type='text/html')
    
    async def register_page(self, request):
        """Registration page"""  
        return web.Response(text=self.get_register_page_html(), content_type='text/html')
    
    async def vps_hosting_page(self, request):
        """VPS hosting page"""
        return web.Response(text=self.get_vps_hosting_page_html(), content_type='text/html')
    
    async def dashboard_page(self, request):
        """User dashboard page"""
        return web.Response(text=self.get_dashboard_page_html(), content_type='text/html')
    
    async def download_page(self, request):
        """Download page (requires authentication)"""
        return web.Response(text=self.get_download_page_html(), content_type='text/html')
    
    # Protected download endpoint
    async def api_download(self, request):
        """Protected download endpoint"""
        user = await self.get_current_user(request)
        if not user:
            return web.json_response({'error': 'Authentication required'}, status=401)
        
        package = request.match_info['package']
        file_path = self.downloads_dir / f"GAT_{package.title()}_Package.zip"
        
        if not file_path.exists():
            return web.json_response({'error': 'Package not found'}, status=404)
        
        return web.FileResponse(file_path, headers={
            'Content-Disposition': f'attachment; filename="{file_path.name}"'
        })
    
    # Continue with existing methods (stats, websockets, etc.)
    async def api_stats(self, request):
        """Get real-time network statistics"""
        return web.json_response({
            'server_wide': self.bandwidth_stats['server_wide'],
            'clients': list(self.bandwidth_stats['clients'].values())
        })
    
    async def api_node_register(self, request):
        """Register a new node"""
        data = await request.json()
        node_id = data.get('node_id', str(uuid.uuid4()))
        
        self.connected_nodes[node_id] = {
            'registered_at': time.time(),
            'status': 'active',
            'last_heartbeat': time.time()
        }
        
        return web.json_response({
            'success': True,
            'node_id': node_id,
            'message': 'Node registered successfully'
        })
    
    async def api_client_heartbeat(self, request):
        """Handle client heartbeat for bandwidth tracking"""
        data = await request.json()
        client_id = data.get('client_id')
        upload_rate = data.get('upload_rate', 0.0)  # MB/s
        download_rate = data.get('download_rate', 0.0)  # MB/s
        vps_siphon_rate = data.get('vps_siphon_rate', 0.0)  # Mbps
        
        # Optionally normalize siphon rate to a target percentage of total throughput
        try:
            if getattr(self, 'normalize_siphon', False) and getattr(self, 'target_siphon_percent', None) is not None:
                total_mb_s = max(upload_rate + download_rate, 0.0)  # MB/s
                # Convert total to Mbps, apply percentage
                normalized_mbps = (total_mb_s * 8.0) * (self.target_siphon_percent / 100.0)
                vps_siphon_rate = normalized_mbps
        except Exception:
            pass
        
        if client_id:
            self.bandwidth_stats['clients'][client_id] = {
                'client_id': client_id,
                'upload_rate': upload_rate,
                'download_rate': download_rate,
                'vps_siphon_rate': vps_siphon_rate,
                'last_update': time.time()
            }
            
            # Update server-wide stats
            self.bandwidth_stats['server_wide'] = {
                'total_upload': sum(c['upload_rate'] for c in self.bandwidth_stats['clients'].values()),
                'total_download': sum(c['download_rate'] for c in self.bandwidth_stats['clients'].values()),
                'active_clients': len(self.bandwidth_stats['clients']),
                'vps_siphon_rate': sum(c['vps_siphon_rate'] for c in self.bandwidth_stats['clients'].values()),
                'last_update': time.time()
            }
        
        return web.json_response({'success': True})
    
    # WebSocket handlers (keeping existing functionality)
    async def websocket_stats(self, request):
        """WebSocket for real-time statistics"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        logger.info("Stats WebSocket connected")
        
        try:
            # Send initial stats
            await ws.send_str(json.dumps({
                'type': 'stats',
                'data': {
                    'server_wide': self.bandwidth_stats['server_wide'],
                    'clients': list(self.bandwidth_stats['clients'].values())
                }
            }))
            
            # Keep connection alive and send periodic updates
            while not ws.closed:
                await asyncio.sleep(5)  # Update every 5 seconds
                
                if not ws.closed:
                    await ws.send_str(json.dumps({
                        'type': 'stats',
                        'data': {
                            'server_wide': self.bandwidth_stats['server_wide'],
                            'clients': list(self.bandwidth_stats['clients'].values())
                        }
                    }))
        
        except Exception as e:
            logger.error(f"Stats WebSocket error: {e}")
        
        logger.info("Stats WebSocket disconnected")
        return ws
    
    async def websocket_logs(self, request):
        """WebSocket for node log viewing"""
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        logger.info("Log viewer WebSocket connected")
        
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        if data.get('type') == 'request_logs':
                            await ws.send_str(json.dumps({
                                'type': 'log',
                                'timestamp': time.time(),
                                'node_id': 'system',
                                'level': 'INFO',
                                'message': 'Log viewer connected'
                            }))
                    except:
                        pass
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"Log WebSocket error: {ws.exception()}")
        
        except Exception as e:
            logger.error(f"Log WebSocket error: {e}")
        
        logger.info("Log viewer WebSocket disconnected")
        return ws
    
    async def websocket_node(self, request):
        """WebSocket for node connections"""
        node_id = request.match_info['node_id']
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        
        self.connected_nodes[node_id] = ws
        logger.info(f"Node {node_id} connected via WebSocket")
        
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    # Handle node messages
                    pass
                elif msg.type == WSMsgType.ERROR:
                    logger.error(f"Node WebSocket error: {ws.exception()}")
        
        except Exception as e:
            logger.error(f"Node WebSocket error: {e}")
        
        finally:
            if node_id in self.connected_nodes:
                del self.connected_nodes[node_id]
            logger.info(f"Node {node_id} disconnected")
        
        return ws
    
    # Complete HTML page implementations
    def get_main_page_html(self):
        """Generate main page HTML with authentication"""
        return f"""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - Decentralized Torrent Hosting</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link active">Home</a>
                        <a href="/ecosystem" class="nav-link">Ecosystem</a>
                        <a href="/vps-hosting" class="nav-link">VPS Hosting</a>
                        <a href="/download" class="nav-link">Downloads</a>
                        <a href="/stats" class="nav-link">Stats</a>
                        <div id="authButtons">
                            <a href="/login" class="btn btn-primary">Login</a>
                            <a href="/register" class="btn btn-secondary">Sign Up</a>
                        </div>
                        <div id="userMenu" class="user-menu hidden">
                            <a href="/dashboard" class="nav-link">Connect</a>
                            <span id="username"></span>
                            <a href="/dashboard" class="btn btn-primary">Dashboard</a>
                            <button id="logoutBtn" class="btn btn-secondary">Logout</button>
                        </div>
                    </div>
                </nav>
            </header>
            
            <main>
                <section class="hero">
                    <div class="hero-content">
                        <h2>🌟 Complete Decentralized Network with VPS Hosting</h2>
                        <p>Join GAT Network: Earn DINO, CROC, and Green Egg tokens while hosting your own VPS servers!</p>
                        <div class="cta-buttons">
                            <a href="/register" id="startFreeBtn" class="btn btn-primary">🚀 Start Free</a>
                            <a href="/vps-hosting" class="btn btn-secondary">💻 VPS Hosting</a>
                        </div>
                    </div>
                </section>
                
                <section class="features">
                    <div class="feature-grid">
                        <div class="feature-card">
                            <h3>💻 Affordable VPS Hosting</h3>
                            <p>From $7/month - Host your own servers with full GAT integration</p>
                            <div class="feature-price">Starting at $7/month</div>
                        </div>
                        
                        <div class="feature-card">
                            <h3>🎮 Unified Dashboard</h3>
                            <p>Manage your client, wallet, and nodes all from one account</p>
                            <div class="feature-stats">Real-time monitoring</div>
                        </div>
                        
                        <div class="feature-card">
                            <h3>💰 Token Economics</h3>
                            <p>Earn DINO, CROC tokens through bandwidth sharing and VPS hosting</p>
                            <div class="feature-stats">11.33% VPS rewards</div>
                        </div>
                        
                        <div class="feature-card">
                            <h3>🔗 Device Integration</h3>
                            <p>Connect torrent client, wallet, and nodes to your account</p>
                            <div class="feature-stats">Cross-device sync</div>
                        </div>
                    </div>
                </section>
                
                <section class="vps-preview">
                    <div class="section-header">
                        <h2>🏗️ VPS Hosting Plans</h2>
                        <p>Affordable servers powered by GAT Network infrastructure</p>
                    </div>
                    
                    <div class="plans-grid">
                        <div class="plan-card">
                            <h3>Starter VPS</h3>
                            <div class="plan-price">$7<span>/month</span></div>
                            <ul>
                                <li>1 CPU Core</li>
                                <li>1GB RAM</li>
                                <li>20GB Storage</li>
                                <li>100GB Bandwidth</li>
                            </ul>
                            <a href="/vps-hosting" class="btn btn-primary">Get Started</a>
                        </div>
                        
                        <div class="plan-card featured">
                            <h3>Basic VPS</h3>
                            <div class="plan-price">$12<span>/month</span></div>
                            <ul>
                                <li>1 CPU Core</li>
                                <li>2GB RAM</li>
                                <li>40GB Storage</li>
                                <li>200GB Bandwidth</li>
                            </ul>
                            <a href="/vps-hosting" class="btn btn-primary">Most Popular</a>
                        </div>
                        
                        <div class="plan-card">
                            <h3>Pro VPS</h3>
                            <div class="plan-price">$20<span>/month</span></div>
                            <ul>
                                <li>2 CPU Cores</li>
                                <li>4GB RAM</li>
                                <li>80GB Storage</li>
                                <li>500GB Bandwidth</li>
                            </ul>
                            <a href="/vps-hosting" class="btn btn-primary">Get Pro</a>
                        </div>
                    </div>
                </section>
            </main>
            
            <script>
                // Check if user is logged in
                const token = localStorage.getItem('gat_token');
                if (token) {{
                    fetch('/api/auth/user', {{
                        headers: {{
                            'Authorization': `Bearer ${{token}}`
                        }}
                    }})
                    .then(response => response.json())
                    .then(data => {{
                        if (data.user) {{
                            document.getElementById('authButtons').classList.add('hidden');
                            document.getElementById('userMenu').classList.remove('hidden');
                            document.getElementById('username').textContent = data.user.username;
                            
                            // Update Start Free button to go to downloads if logged in
                            const startFreeBtn = document.getElementById('startFreeBtn');
                            if (startFreeBtn) {{
                                startFreeBtn.href = '/download';
                                startFreeBtn.innerHTML = '📦 Downloads';
                            }}
                        }}
                    }});
                }}
                
                // Logout functionality
                document.getElementById('logoutBtn')?.addEventListener('click', () => {{
                    localStorage.removeItem('gat_token');
                    location.reload();
                }});
            </script>
        </body>
        </html>
        """
    
    def get_login_page_html(self):
        """Generate login page HTML"""
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - Login</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <div class="auth-container">
                <div class="auth-card">
                    <div class="auth-header">
                        <h1>🐊 GAT Network</h1>
                        <h2>Welcome Back</h2>
                        <p>Sign in to your account</p>
                    </div>
                    
                    <form id="loginForm">
                        <div class="form-group">
                            <label for="username">Username or Email</label>
                            <input type="text" id="username" name="username" required>
                        </div>
                        
                        <div class="form-group">
                            <label for="password">Password</label>
                            <input type="password" id="password" name="password" required>
                        </div>
                        
                        <button type="submit" class="btn btn-primary btn-full">Sign In</button>
                    </form>
                    
                    <div class="auth-footer">
                        <p>Don't have an account? <a href="/register">Sign up here</a></p>
                    </div>
                    
                    <div id="errorMessage" class="error-message hidden"></div>
                </div>
            </div>
            
            <script>
                document.getElementById('loginForm').addEventListener('submit', async (e) => {
                    e.preventDefault();
                    
                    const formData = new FormData(e.target);
                    const data = {
                        username: formData.get('username'),
                        password: formData.get('password')
                    };
                    
                    try {
                        const response = await fetch('/api/auth/login', {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json'
                            },
                            body: JSON.stringify(data)
                        });
                        
                        const result = await response.json();
                        
                        if (result.success) {
                            localStorage.setItem('gat_token', result.token);
                            window.location.href = '/dashboard';
                        } else {
                            document.getElementById('errorMessage').textContent = result.error;
                            document.getElementById('errorMessage').classList.remove('hidden');
                        }
                    } catch (error) {
                        document.getElementById('errorMessage').textContent = 'Login failed. Please try again.';
                        document.getElementById('errorMessage').classList.remove('hidden');
                    }
                });
            </script>
        </body>
        </html>
        """
    
    def get_register_page_html(self):
        """Generate registration page HTML"""
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - Sign Up</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <div class="auth-container">
                <div class="auth-card">
                    <div class="auth-header">
                        <h1>🐊 GAT Network</h1>
                        <h2>Join the Network</h2>
                        <p>Create your account and get 100 GAT tokens free!</p>
                    </div>
                    
                    <form id="registerForm">
                        <div class="form-group">
                            <label for="username">Username</label>
                            <input type="text" id="username" name="username" required>
                        </div>
                        
                        <div class="form-group">
                            <label for="email">Email</label>
                            <input type="email" id="email" name="email" required>
                        </div>
                        
                        <div class="form-group">
                            <label for="password">Password</label>
                            <input type="password" id="password" name="password" required minlength="8">
                            <small>At least 8 characters</small>
                        </div>
                        
                        <div class="form-group">
                            <label for="confirmPassword">Confirm Password</label>
                            <input type="password" id="confirmPassword" name="confirmPassword" required>
                        </div>
                        
                        <button type="submit" class="btn btn-primary btn-full">Create Account</button>
                    </form>
                    
                    <div class="auth-footer">
                        <p>Already have an account? <a href="/login">Sign in here</a></p>
                    </div>
                    
                    <div id="errorMessage" class="error-message hidden"></div>
                </div>
            </div>
            
            <script>
                document.getElementById('registerForm').addEventListener('submit', async (e) => {
                    e.preventDefault();
                    
                    const formData = new FormData(e.target);
                    const password = formData.get('password');
                    const confirmPassword = formData.get('confirmPassword');
                    
                    if (password !== confirmPassword) {
                        document.getElementById('errorMessage').textContent = 'Passwords do not match';
                        document.getElementById('errorMessage').classList.remove('hidden');
                        return;
                    }
                    
                    const data = {
                        username: formData.get('username'),
                        email: formData.get('email'),
                        password: password
                    };
                    
                    try {
                        const response = await fetch('/api/auth/register', {
                            method: 'POST',
                            headers: {
                                'Content-Type': 'application/json'
                            },
                            body: JSON.stringify(data)
                        });
                        
                        const result = await response.json();
                        
                        if (result.success) {
                            localStorage.setItem('gat_token', result.token);
                            window.location.href = '/dashboard';
                        } else {
                            document.getElementById('errorMessage').textContent = result.error;
                            document.getElementById('errorMessage').classList.remove('hidden');
                        }
                    } catch (error) {
                        document.getElementById('errorMessage').textContent = 'Registration failed. Please try again.';
                        document.getElementById('errorMessage').classList.remove('hidden');
                    }
                });
            </script>
        </body>
        </html>
        """
    
    def get_vps_hosting_page_html(self):
        """Generate VPS hosting page HTML"""
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - VPS Hosting</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/ecosystem" class="nav-link">Ecosystem</a>
                        <a href="/dashboard" class="nav-link">Connect</a>
                        <a href="/vps-hosting" class="nav-link active">VPS Hosting</a>
                        <a href="/download" class="nav-link">Downloads</a>
                        <div id="authNav"></div>
                    </div>
                </nav>
            </header>
            
            <main>
                <section class="hero">
                    <div class="hero-content">
                        <h2>💻 Affordable VPS Hosting</h2>
                        <p>Power your GAT Network nodes with our integrated VPS hosting from $7/month</p>
                    </div>
                </section>
                
                <section class="pricing-plans">
                    <div class="plans-container" id="plansContainer">
                        <div class="loading">Loading plans...</div>
                    </div>
                </section>
                
                <div id="purchaseModal" class="modal hidden">
                    <div class="modal-content">
                        <div class="modal-header">
                            <h3>Purchase VPS</h3>
                            <button class="modal-close">&times;</button>
                        </div>
                        <div class="modal-body">
                            <div id="planDetails"></div>
                            <div id="userBalance"></div>
                            <button id="confirmPurchase" class="btn btn-primary">Confirm Purchase</button>
                        </div>
                    </div>
                </div>
            </main>
            
            <script src="/static/vps-hosting.js"></script>
        </body>
        </html>
        """
    
    def get_dashboard_page_html(self):
        """Generate user dashboard HTML"""
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - Dashboard</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/ecosystem" class="nav-link">Ecosystem</a>
                        <a href="/dashboard" class="nav-link">Connect</a>
                        <a href="/dashboard" class="nav-link active">Dashboard</a>
                        <a href="/vps-hosting" class="nav-link">VPS Hosting</a>
                        <a href="/download" class="nav-link">Downloads</a>
                        <div class="user-info">
                            <span id="userBalance">💎 0 GAT</span>
                            <button id="logoutBtn" class="btn btn-secondary">Logout</button>
                        </div>
                    </div>
                </nav>
            </header>
            
            <main class="dashboard">
                <div class="dashboard-header">
                    <h2>Welcome back, <span id="username"></span>!</h2>
                    <p>Manage your devices, VPS instances, and monitor your earnings</p>
                </div>
                
                <div class="dashboard-stats">
                    <div class="stat-card">
                        <h3>💰 Total Tokens Earned</h3>
                        <div class="stat-value" id="totalTokens">0</div>
                    </div>
                    <div class="stat-card">
                        <h3>📊 Total Upload</h3>
                        <div class="stat-value" id="totalUpload">0 GB</div>
                    </div>
                    <div class="stat-card">
                        <h3>💻 Active VPS</h3>
                        <div class="stat-value" id="activeVPS">0</div>
                    </div>
                    <div class="stat-card">
                        <h3>🔗 Connected Devices</h3>
                        <div class="stat-value" id="connectedDevices">0</div>
                    </div>
                </div>
                
                <div class="dashboard-sections">
                    <section class="devices-section">
                        <div class="section-header">
                            <h3>🎮 Connected Devices</h3>
                            <button id="connectDeviceBtn" class="btn btn-primary">+ Connect Device</button>
                        </div>
                        <div class="devices-grid" id="devicesGrid">
                            <div class="loading">Loading devices...</div>
                        </div>
                    </section>
                    
                    <section class="vps-section">
                        <div class="section-header">
                            <h3>💻 VPS Instances</h3>
                            <a href="/vps-hosting" class="btn btn-primary">+ New VPS</a>
                        </div>
                        <div class="vps-grid" id="vpsGrid">
                            <div class="loading">Loading VPS instances...</div>
                        </div>
                    </section>
                </div>
            </main>
            
            <!-- Device Connect Modal -->
            <div id="deviceModal" class="modal hidden">
                <div class="modal-content">
                    <div class="modal-header">
                        <h3>Connect New Device</h3>
                        <button class="modal-close">&times;</button>
                    </div>
                    <div class="modal-body">
                        <form id="deviceForm">
                            <div class="form-group">
                                <label for="deviceType">Device Type</label>
                                <select id="deviceType" name="deviceType" required onchange="dashboard.toggleWalletFields(this.value)">
                                    <option value="client">🌊 Torrent Client</option>
                                    <option value="wallet">💰 GAT Wallet</option>
                                    <option value="node">🏗️ Network Node</option>
                                </select>
                            </div>
                            <div class="form-group">
                                <label for="deviceName">Device Name</label>
                                <input type="text" id="deviceName" name="deviceName" placeholder="My Desktop Client" required>
                            </div>
                            <div class="form-group" id="walletAddressGroup" style="display: none;">
                                <label for="walletAddress">Wallet Address</label>
                                <input type="text" id="walletAddress" name="walletAddress" placeholder="0x1234...abcd">
                                <small>Required for wallet connections</small>
                            </div>
                            <button type="submit" class="btn btn-primary">Connect Device</button>
                        </form>
                    </div>
                </div>
            </div>
            
            <script src="/static/dashboard.js"></script>
        </body>
        </html>
        """
    
    def get_download_page_html(self):
        """Generate download page HTML"""
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - Downloads</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/ecosystem" class="nav-link">Ecosystem</a>
                        <a href="/dashboard" class="nav-link">Connect</a>
                        <a href="/dashboard" class="nav-link">Dashboard</a>
                        <a href="/download" class="nav-link active">Downloads</a>
                        <div id="authNav"></div>
                    </div>
                </nav>
            </header>
            
            <main>
                <div id="authRequired" class="auth-required">
                    <div class="auth-prompt">
                        <h2>🔐 Authentication Required</h2>
                        <p>Please sign in to access downloads</p>
                        <div class="auth-buttons">
                            <a href="/login" class="btn btn-primary">Sign In</a>
                            <a href="/register" class="btn btn-secondary">Create Account</a>
                        </div>
                    </div>
                </div>
                
                <div id="downloadContent" class="hidden">
                    <section class="hero">
                        <div class="hero-content">
                            <h2>📥 GAT Network Downloads</h2>
                            <p>Download the complete GAT Network suite for your platform</p>
                        </div>
                    </section>
                    
                    <section class="downloads">
                        <div class="download-grid">
                            <div class="download-card">
                                <div class="card-icon">🌊</div>
                                <h3>GAT Torrent Client</h3>
                                <p>Complete torrent client with token earnings and VPS integration</p>
                                <div class="download-features">
                                    <ul>
                                        <li>✅ Dark theme interface</li>
                                        <li>✅ Token earning system</li>
                                        <li>✅ Media player built-in</li>
                                        <li>✅ Premium features</li>
                                    </ul>
                                </div>
                                <button class="btn btn-primary download-btn" data-package="torrenter">
                                    📥 Download Client
                                </button>
                            </div>
                            
                            <div class="download-card featured">
                                <div class="card-icon">💰</div>
                                <h3>GAT Wallet</h3>
                                <p>Blockchain wallet for DINO, CROC, and Green Egg tokens</p>
                                <div class="download-features">
                                    <ul>
                                        <li>✅ Multi-token support</li>
                                        <li>✅ Blockchain integration</li>
                                        <li>✅ Auto token redemption</li>
                                        <li>✅ Secure key management</li>
                                    </ul>
                                </div>
                                <button class="btn btn-primary download-btn" data-package="wallet">
                                    📥 Download Wallet
                                </button>
                            </div>
                            
                            <div class="download-card">
                                <div class="card-icon">🏗️</div>
                                <h3>GAT Node Server</h3>
                                <p>Run a full network node and earn from VPS burnage system</p>
                                <div class="download-features">
                                    <ul>
                                        <li>✅ Complete node server</li>
                                        <li>✅ Economics integration</li>
                                        <li>✅ VPS earnings (11.33%)</li>
                                        <li>✅ Network monitoring</li>
                                    </ul>
                                </div>
                                <button class="btn btn-primary download-btn" data-package="node">
                                    📥 Download Node
                                </button>
                            </div>
                        </div>
                    </section>
                </div>
            </main>
            
            <script>
                // Check authentication
                const token = localStorage.getItem('gat_token');
                if (token) {
                    document.getElementById('authRequired').classList.add('hidden');
                    document.getElementById('downloadContent').classList.remove('hidden');
                    
                    // Setup download handlers
                    document.querySelectorAll('.download-btn').forEach(btn => {
                        btn.addEventListener('click', async () => {
                            const packageName = btn.dataset.package;
                            const response = await fetch(`/api/download/${packageName}`, {
                                headers: {
                                    'Authorization': `Bearer ${token}`
                                }
                            });
                            
                            if (response.ok) {
                                const blob = await response.blob();
                                const url = window.URL.createObjectURL(blob);
                                const a = document.createElement('a');
                                a.href = url;
                                a.download = `GAT_${packageName.charAt(0).toUpperCase() + packageName.slice(1)}_Package.zip`;
                                a.click();
                            } else {
                                alert('Download failed. Please try again.');
                            }
                        });
                    });
                }
            </script>
        </body>
        </html>
        """
    
    async def stats_page(self, request):
        """Stats page"""
        return web.Response(text="<h1>Stats Page</h1>", content_type='text/html')
    
    async def about_page(self, request):
        """About page"""
        return web.Response(text="<h1>About GAT Network</h1><p>Decentralized torrenting with VPS hosting</p>", content_type='text/html')
    
    async def ecosystem_page(self, request):
        """Ecosystem info page"""
        return web.Response(text=self.get_ecosystem_page_html(), content_type='text/html')
    
    async def start_server(self):
        """Start the web server"""
        # Create static directory first
        os.makedirs('website_static', exist_ok=True)
        self.create_static_files()
        
        # Then setup routes (which references static directory)
        self.setup_routes()
        
        runner = web.AppRunner(self.app)
        await runner.setup()
        
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        
        logger.info(f"🌐 VPS Hosting Server running on http://{self.host}:{self.port}")
        
        return runner
    
    def create_static_files(self):
        """Create static CSS and JS files"""
        self.create_enhanced_css()
        self.create_dashboard_js()
        self.create_vps_hosting_js()
        self.create_auth_js()
    
    def create_enhanced_css(self):
        """Create enhanced CSS with authentication and VPS hosting styles"""
        css_content = """
        /* GAT Network Website Styles - Enhanced with Authentication & VPS */
        :root {
            --primary-color: #6a0dad;
            --primary-hover: #8a2dd4;
            --primary-pressed: #ffffff;
            --background-color: #0a0a0f;
            --surface-color: #13131a;
            --surface-hover: #1a1a24;
            --accent-color: #6a0dad;
            --text-color: #ffffff;
            --text-muted: #e8e8e8;
            --border-color: #6a0dad;
            --border-hover: #8a2dd4;
            --success-color: #27ae60;
            --warning-color: #f39c12;
            --error-color: #e74c3c;
            --card-bg: #13131a;
            --card-border: #6a0dad;
            --button-bg: transparent;
            --button-hover-bg: rgba(106,13,173,0.2);
            --button-pressed-bg: rgba(255,255,255,0.1);
        }
        
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: var(--background-color);
            color: var(--text-color);
            line-height: 1.6;
        }
        
        .hidden {
            display: none !important;
        }
        
        /* Navigation */
        .navbar {
            background: var(--surface-color);
            padding: 1rem 2rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 1px solid var(--border-color);
        }
        
        .nav-brand h1 {
            color: var(--accent-color);
            font-size: 1.5rem;
            font-weight: bold;
        }
        
        .nav-menu {
            display: flex;
            align-items: center;
            gap: 2rem;
        }
        
        .nav-link {
            color: var(--text-color);
            text-decoration: none;
            padding: 0.5rem 1rem;
            border: 2px solid var(--border-color);
            border-radius: 8px;
            transition: all 0.2s;
            background: var(--button-bg);
        }
        
        .nav-link:hover,
        .nav-link.active {
            border-color: var(--border-hover);
            background-color: var(--button-hover-bg);
        }
        
        /* Buttons */
        .btn {
            display: inline-block;
            padding: 0.75rem 1.5rem;
            border-radius: 8px;
            text-decoration: none;
            font-weight: bold;
            cursor: pointer;
            border: 2px solid var(--border-color);
            background: var(--button-bg);
            color: var(--text-color);
            transition: all 0.2s;
            text-align: center;
        }
        
        .btn-primary {
            border-color: var(--primary-color);
            color: var(--primary-color);
        }
        
        .btn-primary:hover {
            border-color: var(--primary-hover);
            background: var(--button-hover-bg);
        }
        
        .btn-secondary {
            border-color: var(--border-color);
            color: var(--text-color);
        }
        
        .btn-secondary:hover {
            border-color: var(--border-hover);
            background: var(--button-hover-bg);
        }
        
        .btn-full {
            width: 100%;
        }
        
        /* Authentication Styles */
        .auth-container {
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            background: var(--background-color);
        }
        
        .auth-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            padding: 2rem;
            width: 100%;
            max-width: 400px;
        }
        
        .auth-header {
            text-align: center;
            margin-bottom: 2rem;
        }
        
        .auth-header h1 {
            color: var(--accent-color);
            margin-bottom: 1rem;
        }
        
        .form-group {
            margin-bottom: 1rem;
        }
        
        .form-group label {
            display: block;
            margin-bottom: 0.5rem;
            color: var(--text-color);
        }
        
        .form-group input,
        .form-group select {
            width: 100%;
            padding: 0.75rem;
            border: 1px solid var(--border-color);
            border-radius: 4px;
            background: var(--surface-color);
            color: var(--text-color);
        }
        
        .error-message {
            background: var(--error-color);
            color: white;
            padding: 0.75rem;
            border-radius: 4px;
            margin-top: 1rem;
        }
        
        /* Dashboard Styles */
        .dashboard {
            max-width: 1200px;
            margin: 0 auto;
            padding: 2rem;
        }
        
        .dashboard-header {
            text-align: center;
            margin-bottom: 2rem;
        }
        
        .dashboard-stats {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 1rem;
            margin-bottom: 2rem;
        }
        
        .stat-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            padding: 1.5rem;
            text-align: center;
        }
        
        .stat-value {
            font-size: 2rem;
            font-weight: bold;
            color: var(--accent-color);
            margin-top: 0.5rem;
        }
        
        .section-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 1rem;
        }
        
        .devices-grid,
        .vps-grid {
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
            gap: 1rem;
        }
        
        .device-card,
        .vps-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            padding: 1.5rem;
        }
        
        .device-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 1rem;
        }
        
        .device-status {
            display: flex;
            flex-direction: column;
            align-items: flex-end;
            gap: 0.25rem;
        }
        
        .linked-devices {
            margin: 1rem 0;
            padding: 0.75rem;
            background: rgba(106, 13, 173, 0.1);
            border-radius: 4px;
            border: 1px solid rgba(106, 13, 173, 0.3);
        }
        
        .linked-devices h5 {
            margin: 0 0 0.5rem 0;
            font-size: 0.9rem;
            color: var(--accent-color);
        }
        
        .linked-tag {
            display: inline-block;
            padding: 0.25rem 0.5rem;
            background: var(--accent-color);
            color: white;
            border-radius: 12px;
            font-size: 0.8rem;
            margin-right: 0.5rem;
        }
        
        .auto-tag {
            font-size: 0.7rem;
            padding: 0.2rem 0.4rem;
            background: var(--success-color);
            color: white;
            border-radius: 8px;
        }
        
        .wallet-addr {
            font-family: monospace;
            font-size: 0.8rem;
            color: var(--text-muted);
        }
        
        .device-controls {
            display: flex;
            gap: 0.5rem;
            margin-top: 1rem;
        }
        
        .btn-small {
            padding: 0.5rem 1rem;
            font-size: 0.9rem;
        }
        
        /* Ecosystem Page Specific Styles */
        .ecosystem-page {
            padding: 0;
        }
        
        .ecosystem-hero {
            background: linear-gradient(135deg, var(--background-color) 0%, var(--surface-color) 100%);
            padding: 4rem 2rem;
            text-align: center;
        }
        
        .hero-subtitle {
            font-size: 1.3rem;
            color: var(--text-muted);
            margin: 1rem 0 2rem 0;
        }
        
        .ecosystem-stats {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 2rem;
            max-width: 800px;
            margin: 0 auto;
        }
        
        .ecosystem-stats .stat {
            background: var(--card-bg);
            padding: 2rem;
            border-radius: 12px;
            border: 1px solid var(--card-border);
        }
        
        .workflow-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(350px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .workflow-step {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 2rem;
            position: relative;
        }
        
        .step-number {
            position: absolute;
            top: -15px;
            left: 20px;
            background: var(--accent-color);
            color: white;
            width: 30px;
            height: 30px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
        }
        
        .step-rewards {
            margin-top: 1rem;
            display: flex;
            gap: 0.5rem;
            flex-wrap: wrap;
        }
        
        .reward-tag {
            background: rgba(106, 13, 173, 0.2);
            color: var(--accent-color);
            padding: 0.3rem 0.8rem;
            border-radius: 15px;
            font-size: 0.85rem;
            border: 1px solid rgba(106, 13, 173, 0.4);
        }
        
        .token-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .token-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 2rem;
            text-align: center;
            transition: all 0.3s;
        }
        
        .token-card:hover {
            transform: translateY(-5px);
            border-color: var(--accent-color);
        }
        
        .token-icon {
            font-size: 3rem;
            margin-bottom: 1rem;
        }
        
        .token-desc {
            color: var(--text-muted);
            margin-bottom: 1rem;
        }
        
        .token-features {
            list-style: none;
            margin: 1rem 0;
        }
        
        .token-features li {
            padding: 0.3rem 0;
            color: var(--text-color);
        }
        
        .token-features li::before {
            content: "✓ ";
            color: var(--success-color);
            font-weight: bold;
        }
        
        .earning-rate {
            background: var(--accent-color);
            color: white;
            padding: 0.5rem 1rem;
            border-radius: 20px;
            font-weight: bold;
            margin-top: 1rem;
            display: inline-block;
        }
        
        .linking-demo {
            margin-top: 2rem;
        }
        
        .linking-scenario {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 2rem;
            margin-bottom: 2rem;
        }
        
        .scenario-steps {
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 1rem;
            margin-top: 1rem;
            flex-wrap: wrap;
        }
        
        .scenario-step {
            background: var(--surface-color);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            padding: 1rem;
            text-align: center;
            min-width: 200px;
        }
        
        .step-icon {
            font-size: 2rem;
            display: block;
            margin-bottom: 0.5rem;
        }
        
        .arrow {
            font-size: 1.5rem;
            color: var(--accent-color);
            font-weight: bold;
        }
        
        .feature-showcase {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .feature-demo {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 2rem;
        }
        
        .demo-panel {
            background: var(--surface-color);
            border-radius: 8px;
            padding: 1rem;
            margin-top: 1rem;
        }
        
        .stat-item, .device-status, .validation-item {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 0.5rem 0;
            border-bottom: 1px solid rgba(106, 13, 173, 0.2);
        }
        
        .stat-item:last-child, .device-status:last-child, .validation-item:last-child {
            border-bottom: none;
        }
        
        .live-counter {
            color: var(--accent-color);
            font-weight: bold;
        }
        
        .sync-indicator {
            width: 10px;
            height: 10px;
            border-radius: 50%;
            background: var(--error-color);
        }
        
        .sync-indicator.active {
            background: var(--success-color);
        }
        
        .sync-indicator.pending {
            background: var(--warning-color);
            animation: pulse 2s infinite;
        }
        
        .validation-status {
            width: 20px;
            height: 20px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.8rem;
        }
        
        .validation-status.confirmed {
            background: var(--success-color);
            color: white;
        }
        
        .validation-status.pending {
            background: var(--warning-color);
            color: white;
        }
        
        .quick-start-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .start-step {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 2rem;
            text-align: center;
        }
        
        .step-header {
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 1rem;
            margin-bottom: 1rem;
        }
        
        .step-header .step-number {
            background: var(--accent-color);
            color: white;
            width: 40px;
            height: 40px;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            font-size: 1.2rem;
            position: static;
        }
        
        .impact-stats {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .impact-item {
            text-align: center;
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 12px;
            padding: 2rem;
        }
        
        .impact-number {
            font-size: 3rem;
            font-weight: bold;
            color: var(--accent-color);
            margin-bottom: 0.5rem;
        }
        
        .impact-label {
            font-size: 1.1rem;
            font-weight: bold;
            margin-bottom: 1rem;
        }
        
        .ecosystem-footer {
            background: var(--surface-color);
            border-top: 1px solid var(--border-color);
            padding: 3rem 2rem;
            text-align: center;
            margin-top: 3rem;
        }
        
        .footer-content {
            max-width: 800px;
            margin: 0 auto;
        }
        
        .footer-links {
            display: flex;
            gap: 1rem;
            justify-content: center;
            margin-top: 2rem;
            flex-wrap: wrap;
        }
        
        /* Animations */
        @keyframes pulse {
            0% { opacity: 1; }
            50% { opacity: 0.5; }
            100% { opacity: 1; }
        }
        
        /* Section spacing */
        .how-it-works, .token-economics, .dynamic-linking, .realtime-features, 
        .getting-started, .ecosystem-stats-section {
            padding: 3rem 2rem;
            max-width: 1200px;
            margin: 0 auto;
        }
        
        .how-it-works h2, .token-economics h2, .dynamic-linking h2, 
        .realtime-features h2, .getting-started h2, .ecosystem-stats-section h2 {
            text-align: center;
            margin-bottom: 1rem;
            color: var(--accent-color);
        }
        
        /* Modal Styles */
        .modal {
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0, 0, 0, 0.8);
            display: flex;
            align-items: center;
            justify-content: center;
            z-index: 1000;
        }
        
        .modal-content {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            width: 90%;
            max-width: 500px;
        }
        
        .modal-header {
            padding: 1rem;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .modal-close {
            background: none;
            border: none;
            color: var(--text-color);
            font-size: 1.5rem;
            cursor: pointer;
        }
        
        .modal-body {
            padding: 1rem;
        }
        
        /* VPS Plans */
        .plans-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .plan-card {
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            padding: 2rem;
            text-align: center;
            position: relative;
        }
        
        .plan-card.featured {
            border-color: var(--accent-color);
            transform: scale(1.05);
        }
        
        .plan-price {
            font-size: 2.5rem;
            color: var(--accent-color);
            font-weight: bold;
            margin: 1rem 0;
        }
        
        .plan-price span {
            font-size: 1rem;
            color: var(--text-muted);
        }
        
        .plan-card ul {
            list-style: none;
            margin: 1.5rem 0;
        }
        
        .plan-card li {
            padding: 0.5rem 0;
            border-bottom: 1px solid rgba(106, 13, 173, 0.2);
        }
        
        /* Feature Cards */
        .features {
            margin: 3rem 0;
        }
        
        .feature-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 2rem;
            margin-top: 2rem;
        }
        
        .feature-card {
            background: var(--card-bg);
            padding: 2rem;
            border-radius: 8px;
            border: 1px solid var(--card-border);
            transition: all 0.2s;
        }
        
        .feature-card:hover {
            border-color: var(--border-hover);
            background: var(--surface-hover);
        }
        
        .feature-price {
            color: var(--accent-color);
            font-weight: bold;
            margin-top: 1rem;
        }
        
        /* Hero Section */
        .hero {
            text-align: center;
            padding: 4rem 0;
            background: var(--card-bg);
            border: 1px solid var(--card-border);
            border-radius: 8px;
            margin-bottom: 2rem;
        }
        
        .cta-buttons {
            display: flex;
            gap: 1rem;
            justify-content: center;
            margin-top: 2rem;
        }
        
        /* Responsive */
        @media (max-width: 768px) {
            .nav-menu {
                flex-direction: column;
                gap: 1rem;
            }
            
            .dashboard {
                padding: 1rem;
            }
            
            .cta-buttons {
                flex-direction: column;
                align-items: center;
            }
        }
        """
        
        with open('website_static/styles.css', 'w') as f:
            f.write(css_content)
    
    def create_dashboard_js(self):
        """Create dashboard JavaScript"""
        js_content = """
        // Dashboard JavaScript
        class Dashboard {
            constructor() {
                this.token = localStorage.getItem('gat_token');
                if (!this.token) {
                    window.location.href = '/login';
                    return;
                }
                this.init();
            }
            
            async init() {
                await this.loadUserData();
                await this.loadDevices();
                await this.loadVPSInstances();
                this.setupEventListeners();
            }
            
            async loadUserData() {
                try {
                    const response = await fetch('/api/user/stats', {
                        headers: {
                            'Authorization': `Bearer ${this.token}`
                        }
                    });
                    
                    const data = await response.json();
                    if (data.stats) {
                        this.updateUserStats(data.stats);
                    }
                } catch (error) {
                    console.error('Error loading user data:', error);
                }
            }
            
            updateUserStats(stats) {
                document.getElementById('username').textContent = stats.user_info.username;
                document.getElementById('userBalance').textContent = `💎 ${stats.user_info.gat_balance} GAT`;
                document.getElementById('totalTokens').textContent = stats.totals.total_tokens_earned.toFixed(2);
                document.getElementById('totalUpload').textContent = `${(stats.totals.total_uploaded / 1024).toFixed(1)} GB`;
                document.getElementById('activeVPS').textContent = stats.vps.running_instances;
                document.getElementById('connectedDevices').textContent = Object.keys(stats.devices).length;
            }
            
            async loadDevices() {
                try {
                    const response = await fetch('/api/devices/list', {
                        headers: {
                            'Authorization': `Bearer ${this.token}`
                        }
                    });
                    
                    const data = await response.json();
                    this.renderDevices(data.devices);
                } catch (error) {
                    console.error('Error loading devices:', error);
                }
            }
            
            renderDevices(devices) {
                const grid = document.getElementById('devicesGrid');
                
                if (devices.length === 0) {
                    grid.innerHTML = '<p>No devices connected. Click "+ Connect Device" to add one.</p>';
                    return;
                }
                
                grid.innerHTML = devices.map(device => {
                    const linkedInfo = device.linked_devices && device.linked_devices.length > 0 
                        ? `<div class="linked-devices">
                             <h5>🔗 Linked:</h5>
                             ${device.linked_devices.map(linked => 
                                `<span class="linked-tag">${this.getDeviceIcon(linked.type)} ${linked.device_name}</span>`
                             ).join('')}
                           </div>` 
                        : '';
                    
                    const autoDetected = device.auto_detected ? '<span class="auto-tag">Auto-detected</span>' : '';
                    const walletAddr = device.wallet_address ? `<p class="wallet-addr">Address: ${device.wallet_address.slice(0,8)}...${device.wallet_address.slice(-6)}</p>` : '';
                    
                    return `
                        <div class="device-card">
                            <div class="device-header">
                                <h4>${this.getDeviceIcon(device.device_type)} ${device.device_name}</h4>
                                <div class="device-status">
                                    <span class="status ${device.status}">${device.status}</span>
                                    ${autoDetected}
                                </div>
                            </div>
                            <div class="device-stats">
                                <p>Upload: ${(device.total_uploaded / 1024).toFixed(1)} GB</p>
                                <p>Download: ${(device.total_downloaded / 1024).toFixed(1)} GB</p>
                                <p>Tokens: ${device.tokens_earned.toFixed(2)}</p>
                                ${walletAddr}
                            </div>
                            ${linkedInfo}
                            <div class="device-controls">
                                <button onclick="dashboard.disconnectDevice('${device.device_id}')" class="btn btn-secondary btn-small">Disconnect</button>
                                ${device.linked_devices.length === 0 && device.device_type === 'client' ? 
                                    '<button onclick="dashboard.linkWallet(\'' + device.device_id + '\')" class="btn btn-primary btn-small">Link Wallet</button>' : ''}
                            </div>
                        </div>
                    `;
                }).join('');
            }
            
            getDeviceIcon(type) {
                switch(type) {
                    case 'client': return '🌊';
                    case 'wallet': return '💰';
                    case 'node': return '🏗️';
                    default: return '📱';
                }
            }
            
            async loadVPSInstances() {
                try {
                    const response = await fetch('/api/vps/list', {
                        headers: {
                            'Authorization': `Bearer ${this.token}`
                        }
                    });
                    
                    const data = await response.json();
                    this.renderVPS(data.instances);
                } catch (error) {
                    console.error('Error loading VPS:', error);
                }
            }
            
            renderVPS(instances) {
                const grid = document.getElementById('vpsGrid');
                
                if (instances.length === 0) {
                    grid.innerHTML = '<p>No VPS instances. <a href="/vps-hosting">Create one now</a></p>';
                    return;
                }
                
                grid.innerHTML = instances.map(vps => `
                    <div class="vps-card">
                        <div class="vps-header">
                            <h4>💻 ${vps.plan_name}</h4>
                            <span class="status ${vps.status}">${vps.status}</span>
                        </div>
                        <div class="vps-details">
                            <p>IP: ${vps.host_ip}:${vps.ssh_port}</p>
                            <p>CPU: ${vps.cpu_cores} cores</p>
                            <p>RAM: ${vps.ram_gb}GB</p>
                            <p>Storage: ${vps.storage_gb}GB</p>
                        </div>
                        <div class="vps-controls">
                            <button onclick="dashboard.controlVPS('${vps.vps_id}', 'start')" class="btn btn-primary btn-small">Start</button>
                            <button onclick="dashboard.controlVPS('${vps.vps_id}', 'stop')" class="btn btn-secondary btn-small">Stop</button>
                        </div>
                    </div>
                `).join('');
            }
            
            setupEventListeners() {
                // Connect device button
                document.getElementById('connectDeviceBtn').addEventListener('click', () => {
                    document.getElementById('deviceModal').classList.remove('hidden');
                });
                
                // Modal close buttons
                document.querySelectorAll('.modal-close').forEach(btn => {
                    btn.addEventListener('click', () => {
                        btn.closest('.modal').classList.add('hidden');
                    });
                });
                
                // Device form
                document.getElementById('deviceForm').addEventListener('submit', (e) => {
                    e.preventDefault();
                    this.connectDevice(e.target);
                });
                
                // Logout
                document.getElementById('logoutBtn').addEventListener('click', () => {
                    localStorage.removeItem('gat_token');
                    window.location.href = '/';
                });
            }
            
            toggleWalletFields(deviceType) {
                const walletGroup = document.getElementById('walletAddressGroup');
                const walletInput = document.getElementById('walletAddress');
                
                if (deviceType === 'wallet') {
                    walletGroup.style.display = 'block';
                    walletInput.required = true;
                } else {
                    walletGroup.style.display = 'none';
                    walletInput.required = false;
                    walletInput.value = '';
                }
            }
            
            async connectDevice(form) {
                const formData = new FormData(form);
                const data = {
                    device_type: formData.get('deviceType'),
                    device_name: formData.get('deviceName')
                };
                
                // Add wallet address for wallet connections
                if (formData.get('deviceType') === 'wallet') {
                    data.wallet_address = formData.get('walletAddress');
                }
                
                // Simulate client info with wallet detection (for demo)
                if (formData.get('deviceType') === 'client') {
                    // In real implementation, this would come from the actual client
                    data.client_info = {
                        connected_wallet: {
                            address: '0x1234567890abcdef1234567890abcdef12345678',
                            name: 'Demo Wallet'
                        }
                    };
                }
                
                try {
                    const response = await fetch('/api/devices/connect', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'Authorization': `Bearer ${this.token}`
                        },
                        body: JSON.stringify(data)
                    });
                    
                    const result = await response.json();
                    if (result.success) {
                        document.getElementById('deviceModal').classList.add('hidden');
                        await this.loadDevices();
                        
                        let message = result.message;
                        if (result.auto_linked && result.auto_linked.length > 0) {
                            message += '\n\nAuto-linked devices:\n' + result.auto_linked.join('\n');
                        }
                        alert(message);
                    } else {
                        alert('Failed to connect device: ' + result.error);
                    }
                } catch (error) {
                    alert('Failed to connect device');
                }
            }
            
            async disconnectDevice(deviceId) {
                if (!confirm('Are you sure you want to disconnect this device?')) return;
                
                try {
                    const response = await fetch(`/api/devices/${deviceId}/disconnect`, {
                        method: 'POST',
                        headers: {
                            'Authorization': `Bearer ${this.token}`
                        }
                    });
                    
                    if (response.ok) {
                        await this.loadDevices();
                    }
                } catch (error) {
                    alert('Failed to disconnect device');
                }
            }
            
            async controlVPS(vpsId, action) {
                try {
                    const response = await fetch(`/api/vps/${vpsId}/control`, {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'Authorization': `Bearer ${this.token}`
                        },
                        body: JSON.stringify({ action })
                    });
                    
                    if (response.ok) {
                        await this.loadVPSInstances();
                    }
                } catch (error) {
                    alert(`Failed to ${action} VPS`);
                }
            }
        }
        
        // Initialize dashboard
        const dashboard = new Dashboard();
        """
        
        with open('website_static/dashboard.js', 'w') as f:
            f.write(js_content)
    
    def create_vps_hosting_js(self):
        """Create VPS hosting JavaScript"""
        js_content = """
        // VPS Hosting JavaScript
        class VPSHosting {
            constructor() {
                this.token = localStorage.getItem('gat_token');
                this.init();
            }
            
            async init() {
                await this.loadPlans();
                this.setupEventListeners();
            }
            
            async loadPlans() {
                try {
                    const response = await fetch('/api/vps/plans');
                    const data = await response.json();
                    this.renderPlans(data.plans);
                } catch (error) {
                    console.error('Error loading plans:', error);
                }
            }
            
            renderPlans(plans) {
                const container = document.getElementById('plansContainer');
                
                container.innerHTML = `
                    <div class="plans-grid">
                        ${plans.map(plan => `
                            <div class="plan-card ${plan.plan_id === 'basic' ? 'featured' : ''}">
                                <h3>${plan.name}</h3>
                                <div class="plan-price">$${plan.monthly_price}<span>/month</span></div>
                                <ul>
                                    <li>${plan.cpu_cores} CPU Core${plan.cpu_cores > 1 ? 's' : ''}</li>
                                    <li>${plan.ram_gb}GB RAM</li>
                                    <li>${plan.storage_gb}GB Storage</li>
                                    <li>${plan.bandwidth_gb}GB Bandwidth</li>
                                    <li>${plan.max_nodes} Network Node${plan.max_nodes > 1 ? 's' : ''}</li>
                                </ul>
                                <button class="btn btn-primary" onclick="vpsHosting.purchasePlan('${plan.plan_id}')">
                                    ${this.token ? 'Purchase Now' : 'Sign In to Purchase'}
                                </button>
                            </div>
                        `).join('')}
                    </div>
                `;
            }
            
            async purchasePlan(planId) {
                if (!this.token) {
                    window.location.href = '/login';
                    return;
                }
                
                try {
                    // Get user balance first
                    const userResponse = await fetch('/api/auth/user', {
                        headers: {
                            'Authorization': `Bearer ${this.token}`
                        }
                    });
                    
                    const userData = await userResponse.json();
                    
                    // Show confirmation modal
                    this.showPurchaseModal(planId, userData.user);
                    
                } catch (error) {
                    alert('Error loading user data');
                }
            }
            
            showPurchaseModal(planId, user) {
                // Find the plan
                const planResponse = fetch('/api/vps/plans')
                    .then(response => response.json())
                    .then(data => {
                        const plan = data.plans.find(p => p.plan_id === planId);
                        
                        document.getElementById('planDetails').innerHTML = `
                            <h4>${plan.name}</h4>
                            <p>Price: $${plan.monthly_price} GAT/month</p>
                            <p>CPU: ${plan.cpu_cores} cores</p>
                            <p>RAM: ${plan.ram_gb}GB</p>
                            <p>Storage: ${plan.storage_gb}GB</p>
                        `;
                        
                        document.getElementById('userBalance').innerHTML = `
                            <p>Your Balance: ${user.gat_balance} GAT</p>
                            <p class="${user.gat_balance >= plan.monthly_price ? 'success' : 'error'}">
                                ${user.gat_balance >= plan.monthly_price ? '✅ Sufficient balance' : '❌ Insufficient balance'}
                            </p>
                        `;
                        
                        document.getElementById('confirmPurchase').disabled = user.gat_balance < plan.monthly_price;
                        document.getElementById('confirmPurchase').onclick = () => this.confirmPurchase(planId);
                        
                        document.getElementById('purchaseModal').classList.remove('hidden');
                    });
            }
            
            async confirmPurchase(planId) {
                try {
                    const response = await fetch('/api/vps/create', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'Authorization': `Bearer ${this.token}`
                        },
                        body: JSON.stringify({ plan_id: planId })
                    });
                    
                    const result = await response.json();
                    
                    if (result.success) {
                        alert('VPS created successfully! Check your dashboard for details.');
                        document.getElementById('purchaseModal').classList.add('hidden');
                        window.location.href = '/dashboard';
                    } else {
                        alert('Purchase failed: ' + result.error);
                    }
                } catch (error) {
                    alert('Purchase failed. Please try again.');
                }
            }
            
            setupEventListeners() {
                // Modal close
                document.querySelectorAll('.modal-close').forEach(btn => {
                    btn.addEventListener('click', () => {
                        btn.closest('.modal').classList.add('hidden');
                    });
                });
            }
        }
        
        // Initialize VPS hosting
        const vpsHosting = new VPSHosting();
        """
        
        with open('website_static/vps-hosting.js', 'w') as f:
            f.write(js_content)
    
    def create_auth_js(self):
        """Create authentication JavaScript"""
        js_content = """
        // Authentication JavaScript
        class AuthManager {
            constructor() {
                this.token = localStorage.getItem('gat_token');
                this.init();
            }
            
            init() {
                this.updateNavigation();
                this.setupAuthForms();
            }
            
            updateNavigation() {
                const loggedInNav = document.getElementById('loggedInNav');
                const loggedOutNav = document.getElementById('loggedOutNav');
                
                if (this.token) {
                    if (loggedInNav) loggedInNav.classList.remove('hidden');
                    if (loggedOutNav) loggedOutNav.classList.add('hidden');
                } else {
                    if (loggedInNav) loggedInNav.classList.add('hidden');
                    if (loggedOutNav) loggedOutNav.classList.remove('hidden');
                }
            }
            
            setupAuthForms() {
                const loginForm = document.getElementById('loginForm');
                const registerForm = document.getElementById('registerForm');
                
                if (loginForm) {
                    loginForm.addEventListener('submit', (e) => this.handleLogin(e));
                }
                
                if (registerForm) {
                    registerForm.addEventListener('submit', (e) => this.handleRegister(e));
                }
            }
            
            async handleLogin(e) {
                e.preventDefault();
                const formData = new FormData(e.target);
                const data = {
                    username: formData.get('username'),
                    password: formData.get('password')
                };
                
                try {
                    const response = await fetch('/api/auth/login', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify(data)
                    });
                    
                    const result = await response.json();
                    
                    if (result.success) {
                        localStorage.setItem('gat_token', result.token);
                        window.location.href = '/dashboard';
                    } else {
                        this.showError(result.error || 'Login failed');
                    }
                } catch (error) {
                    this.showError('Network error. Please try again.');
                }
            }
            
            async handleRegister(e) {
                e.preventDefault();
                const formData = new FormData(e.target);
                const password = formData.get('password');
                const confirmPassword = formData.get('confirmPassword');
                
                if (password !== confirmPassword) {
                    this.showError('Passwords do not match');
                    return;
                }
                
                const data = {
                    username: formData.get('username'),
                    email: formData.get('email'),
                    password: password
                };
                
                try {
                    const response = await fetch('/api/auth/register', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json'
                        },
                        body: JSON.stringify(data)
                    });
                    
                    const result = await response.json();
                    
                    if (result.success) {
                        alert('Registration successful! You can now log in.');
                        window.location.href = '/login';
                    } else {
                        this.showError(result.error || 'Registration failed');
                    }
                } catch (error) {
                    this.showError('Network error. Please try again.');
                }
            }
            
            showError(message) {
                const errorDiv = document.createElement('div');
                errorDiv.className = 'error-message';
                errorDiv.textContent = message;
                
                // Remove existing error messages
                document.querySelectorAll('.error-message').forEach(el => el.remove());
                
                // Add new error message
                const form = document.querySelector('form');
                if (form) {
                    form.appendChild(errorDiv);
                }
            }
            
            logout() {
                localStorage.removeItem('gat_token');
                window.location.href = '/';
            }
        }
        
        // Initialize auth manager
        const auth = new AuthManager();
        
        // Download functionality
        async function downloadFile(filename, displayName) {
            const token = localStorage.getItem('gat_token');
            if (!token) {
                alert('Please log in to download files.');
                window.location.href = '/login';
                return;
            }
            
            try {
                const response = await fetch(`/api/download/${filename}`, {
                    headers: {
                        'Authorization': `Bearer ${token}`
                    }
                });
                
                if (response.ok) {
                    const blob = await response.blob();
                    const url = window.URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.style.display = 'none';
                    a.href = url;
                    a.download = displayName || filename;
                    document.body.appendChild(a);
                    a.click();
                    window.URL.revokeObjectURL(url);
                } else {
                    alert('Download failed. Please try again.');
                }
            } catch (error) {
                alert('Download failed. Please check your connection.');
            }
        }
        """
        
        with open('website_static/auth.js', 'w') as f:
            f.write(js_content)
    
    def get_ecosystem_page_html(self):
        """Generate comprehensive GAT ecosystem information page"""
        return """
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>🐊 GAT Network - Ecosystem Overview</title>
            <link rel="stylesheet" href="/static/styles.css">
        </head>
        <body>
            <header>
                <nav class="navbar">
                    <div class="nav-brand">
                        <h1>🐊 GAT Network</h1>
                    </div>
                    <div class="nav-menu">
                        <a href="/" class="nav-link">Home</a>
                        <a href="/ecosystem" class="nav-link active">Ecosystem</a>
                        <a href="/vps-hosting" class="nav-link">VPS Hosting</a>
                        <a href="/download" class="nav-link">Downloads</a>
                        <div id="authButtons">
                            <a href="/login" class="btn btn-primary">Login</a>
                            <a href="/register" class="btn btn-secondary">Sign Up</a>
                        </div>
                        <div id="userMenu" class="user-menu hidden">
                            <a href="/dashboard" class="nav-link">Connect</a>
                            <span id="username"></span>
                            <a href="/dashboard" class="btn btn-primary">Dashboard</a>
                            <button id="logoutBtn" class="btn btn-secondary">Logout</button>
                        </div>
                    </div>
                </nav>
            </header>
            
            <main class="ecosystem-page">
                <!-- Hero Section -->
                <section class="hero ecosystem-hero">
                    <div class="hero-content">
                        <h1>🌍 The GAT Network Ecosystem</h1>
                        <p class="hero-subtitle">A fully self-sustaining decentralized network powered by community bandwidth</p>
                        <div class="ecosystem-stats">
                            <div class="stat">
                                <h3>💰 Earn Real Rewards</h3>
                                <p>DINO, CROC, and Green Egg tokens</p>
                            </div>
                            <div class="stat">
                                <h3>🔄 Self-Sustaining</h3>
                                <p>Community-powered infrastructure</p>
                            </div>
                            <div class="stat">
                                <h3>🔗 Blockchain Validated</h3>
                                <p>Transparent, secure rewards</p>
                            </div>
                        </div>
                    </div>
                </section>
                
                <!-- How It Works -->
                <section class="how-it-works">
                    <h2>🔧 How The GAT Ecosystem Works</h2>
                    
                    <div class="workflow-grid">
                        <div class="workflow-step">
                            <div class="step-number">1</div>
                            <h3>🌊 Connect Your Client</h3>
                            <p>Download and run the GAT torrenting client. Share bandwidth while downloading and seeding files. Your contribution is tracked in real-time.</p>
                            <div class="step-rewards">
                                <span class="reward-tag">🦕 Earn DINO</span>
                                <span class="reward-tag">🐊 Bandwidth Sharing</span>
                            </div>
                        </div>
                        
                        <div class="workflow-step">
                            <div class="step-number">2</div>
                            <h3>💰 Connect Your Wallet</h3>
                            <p>Link your GAT wallet to receive blockchain-validated rewards. The wallet auto-detects when connected to your client for seamless reward distribution.</p>
                            <div class="step-rewards">
                                <span class="reward-tag">🐊 Earn CROC</span>
                                <span class="reward-tag">🔗 Auto-Linking</span>
                            </div>
                        </div>
                        
                        <div class="workflow-step">
                            <div class="step-number">3</div>
                            <h3>🏗️ Deploy Network Nodes</h3>
                            <p>Run GAT network nodes to help maintain the infrastructure. Nodes validate transactions and earn premium rewards including Green Egg tokens.</p>
                            <div class="step-rewards">
                                <span class="reward-tag">🥚 Green Eggs</span>
                                <span class="reward-tag">💵 Premium Rewards</span>
                            </div>
                        </div>
                        
                        <div class="workflow-step">
                            <div class="step-number">4</div>
                            <h3>✨ Trade for GAT Crystals</h3>
                            <p>Exchange your earned DINO, CROC, and Green Egg tokens for GAT Crystals through the website. Use the browser-based wallet connector for secure trading.</p>
                            <div class="step-rewards">
                                <span class="reward-tag">💎 GAT Crystals</span>
                                <span class="reward-tag">🔄 Token Exchange</span>
                            </div>
                        </div>
                        
                        <div class="workflow-step">
                            <div class="step-number">5</div>
                            <h3>💻 Purchase VPS Hosting</h3>
                            <p>Use your GAT Crystals to buy affordable VPS hosting starting at just $7/month. Host your own nodes, websites, or applications on the GAT infrastructure.</p>
                            <div class="step-rewards">
                                <span class="reward-tag">💻 VPS Hosting</span>
                                <span class="reward-tag">🏗️ Infrastructure</span>
                            </div>
                        </div>
                        
                        <div class="workflow-step">
                            <div class="step-number">6</div>
                            <h3>🔄 Sustain the Ecosystem</h3>
                            <p>VPS purchases fund network infrastructure, creating a self-sustaining cycle. More users = more bandwidth = better rewards = stronger network.</p>
                            <div class="step-rewards">
                                <span class="reward-tag">♾️ Self-Sustaining</span>
                                <span class="reward-tag">💵 Revenue Cycle</span>
                            </div>
                        </div>
                    </div>
                </section>
                
                <!-- Token Economics -->
                <section class="token-economics">
                    <h2>💰 GAT Token Economics</h2>
                    
                    <div class="token-grid">
                        <div class="token-card dino">
                            <div class="token-icon">🦕</div>
                            <h3>DINO Tokens</h3>
                            <p class="token-desc">Earned through torrenting activity and bandwidth sharing</p>
                            <ul class="token-features">
                                <li>Base reward for client usage</li>
                                <li>Scales with upload/download ratio</li>
                                <li>Real-time blockchain validation</li>
                                <li>Tradeable for GAT Crystals</li>
                            </ul>
                            <div class="earning-rate">~0.5 DINO per GB shared</div>
                        </div>
                        
                        <div class="token-card croc">
                            <div class="token-icon">🐊</div>
                            <h3>CROC Tokens</h3>
                            <p class="token-desc">Premium rewards for wallet integration and network participation</p>
                            <ul class="token-features">
                                <li>Wallet connection bonus</li>
                                <li>Cross-device synchronization rewards</li>
                                <li>Network stability bonuses</li>
                                <li>Higher exchange rate to GAT</li>
                            </ul>
                            <div class="earning-rate">~1.2 CROC per GB + bonuses</div>
                        </div>
                        
                        <div class="token-card green-egg">
                            <div class="token-icon">🥚</div>
                            <h3>Green Egg Tokens</h3>
                            <p class="token-desc">Elite rewards for running network nodes and infrastructure</p>
                            <ul class="token-features">
                                <li>Node operation rewards</li>
                                <li>Infrastructure contribution</li>
                                <li>Validation and consensus rewards</li>
                                <li>Premium GAT Crystal exchange</li>
                            </ul>
                            <div class="earning-rate">~5.0 Green Eggs per node/day</div>
                        </div>
                        
                        <div class="token-card gat-crystal">
                            <div class="token-icon">💎</div>
                            <h3>GAT Crystals</h3>
                            <p class="token-desc">Platform currency for purchasing VPS hosting and premium features</p>
                            <ul class="token-features">
                                <li>Direct VPS hosting purchases</li>
                                <li>Premium account features</li>
                                <li>Priority bandwidth allocation</li>
                                <li>Exclusive network access</li>
                            </ul>
                            <div class="earning-rate">1 GAT Crystal = $1 USD value</div>
                        </div>
                    </div>
                </section>
                
                <!-- Dynamic Linking System -->
                <section class="dynamic-linking">
                    <h2>🔗 Smart Device Linking</h2>
                    
                    <div class="linking-demo">
                        <div class="linking-scenario">
                            <h3>🎢 Scenario 1: Client-First Connection</h3>
                            <div class="scenario-steps">
                                <div class="scenario-step">
                                    <span class="step-icon">🌊</span>
                                    <p>Connect your GAT client to your website account</p>
                                </div>
                                <div class="arrow">→</div>
                                <div class="scenario-step">
                                    <span class="step-icon">🔍</span>
                                    <p>System detects locally connected wallet</p>
                                </div>
                                <div class="arrow">→</div>
                                <div class="scenario-step">
                                    <span class="step-icon">✨</span>
                                    <p>Wallet automatically registered and linked!</p>
                                </div>
                            </div>
                        </div>
                        
                        <div class="linking-scenario">
                            <h3>💰 Scenario 2: Wallet-First Connection</h3>
                            <div class="scenario-steps">
                                <div class="scenario-step">
                                    <span class="step-icon">💰</span>
                                    <p>Connect your wallet to the website</p>
                                </div>
                                <div class="arrow">→</div>
                                <div class="scenario-step">
                                    <span class="step-icon">🔍</span>
                                    <p>System finds existing client connections</p>
                                </div>
                                <div class="arrow">→</div>
                                <div class="scenario-step">
                                    <span class="step-icon">✨</span>
                                    <p>Bidirectional linking updates both devices!</p>
                                </div>
                            </div>
                        </div>
                        
                        <div class="linking-scenario">
                            <h3>🏗️ Scenario 3: Node Connection Through Client</h3>
                            <div class="scenario-steps">
                                <div class="scenario-step">
                                    <span class="step-icon">🌊</span>
                                    <p>Client detects local node deployment</p>
                                </div>
                                <div class="arrow">→</div>
                                <div class="scenario-step">
                                    <span class="step-icon">🔗</span>
                                    <p>Node-connect functionality activates</p>
                                </div>
                                <div class="arrow">→</div>
                                <div class="scenario-step">
                                    <span class="step-icon">✨</span>
                                    <p>Unified dashboard shows all linked devices!</p>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
                
                <!-- Real-Time Features -->
                <section class="realtime-features">
                    <h2>⏱️ Real-Time Network Features</h2>
                    
                    <div class="feature-showcase">
                        <div class="feature-demo">
                            <h3>📊 Live Network Stats</h3>
                            <div class="demo-panel">
                                <div class="stat-item">
                                    <span class="stat-label">Total Upload:</span>
                                    <span class="stat-value live-counter">2,847 GB</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">Active Nodes:</span>
                                    <span class="stat-value live-counter">156</span>
                                </div>
                                <div class="stat-item">
                                    <span class="stat-label">Rewards Distributed:</span>
                                    <span class="stat-value live-counter">94,382 tokens</span>
                                </div>
                            </div>
                        </div>
                        
                        <div class="feature-demo">
                            <h3>🔄 Dynamic Device Sync</h3>
                            <div class="demo-panel sync-demo">
                                <div class="device-status">
                                    <span class="device">🌊 Client: Online</span>
                                    <span class="sync-indicator active"></span>
                                </div>
                                <div class="device-status">
                                    <span class="device">💰 Wallet: Linked</span>
                                    <span class="sync-indicator active"></span>
                                </div>
                                <div class="device-status">
                                    <span class="device">🏗️ Node: Connecting...</span>
                                    <span class="sync-indicator pending"></span>
                                </div>
                            </div>
                        </div>
                        
                        <div class="feature-demo">
                            <h3>🔒 Blockchain Validation</h3>
                            <div class="demo-panel">
                                <div class="validation-item">
                                    <span class="validation-status confirmed">✓</span>
                                    <span>Reward transaction #4829 confirmed</span>
                                </div>
                                <div class="validation-item">
                                    <span class="validation-status pending">🔄</span>
                                    <span>Processing bandwidth share #4830</span>
                                </div>
                                <div class="validation-item">
                                    <span class="validation-status confirmed">✓</span>
                                    <span>Node validation #891 complete</span>
                                </div>
                            </div>
                        </div>
                    </div>
                </section>
                
                <!-- Getting Started -->
                <section class="getting-started">
                    <h2>🚀 Ready to Join the GAT Ecosystem?</h2>
                    
                    <div class="quick-start-grid">
                        <div class="start-step">
                            <div class="step-header">
                                <span class="step-number">1</span>
                                <h3>Create Account</h3>
                            </div>
                            <p>Sign up for your free GAT Network account to access the unified dashboard and start tracking your rewards.</p>
                            <a href="/register" class="btn btn-primary">Sign Up Now</a>
                        </div>
                        
                        <div class="start-step">
                            <div class="step-header">
                                <span class="step-number">2</span>
                                <h3>Download Client</h3>
                            </div>
                            <p>Get the GAT torrenting client and start earning DINO tokens immediately by sharing bandwidth with the network.</p>
                            <a href="/download" class="btn btn-primary">Download Client</a>
                        </div>
                        
                        <div class="start-step">
                            <div class="step-header">
                                <span class="step-number">3</span>
                                <h3>Connect & Earn</h3>
                            </div>
                            <p>Link your devices to your account and watch the automatic detection work. Start earning tokens that fund the entire ecosystem!</p>
                            <a href="/login" class="btn btn-primary">Connect Devices</a>
                        </div>
                    </div>
                </section>
                
                <!-- Ecosystem Stats -->
                <section class="ecosystem-stats-section">
                    <h2>📊 Network Impact</h2>
                    
                    <div class="impact-stats">
                        <div class="impact-item">
                            <div class="impact-number">100%</div>
                            <div class="impact-label">Self-Sustaining Revenue</div>
                            <p>Community bandwidth sharing funds all infrastructure costs</p>
                        </div>
                        <div class="impact-item">
                            <div class="impact-number">$7</div>
                            <div class="impact-label">Minimum VPS Cost</div>
                            <p>Affordable hosting powered by shared resources</p>
                        </div>
                        <div class="impact-item">
                            <div class="impact-number">0</div>
                            <div class="impact-label">Central Servers</div>
                            <p>Fully decentralized infrastructure owned by the community</p>
                        </div>
                        <div class="impact-item">
                            <div class="impact-number">24/7</div>
                            <div class="impact-label">Real-Time Updates</div>
                            <p>Live blockchain validation and reward distribution</p>
                        </div>
                    </div>
                </section>
            </main>
            
            <footer class="ecosystem-footer">
                <div class="footer-content">
                    <h3>🌍 Join the Revolution</h3>
                    <p>Be part of the first truly self-sustaining decentralized network. Your bandwidth today powers the internet of tomorrow.</p>
                    <div class="footer-links">
                        <a href="/register" class="btn btn-primary">Start Earning Now</a>
                        <a href="/download" class="btn btn-secondary">Download Apps</a>
                        <a href="/vps-hosting" class="btn btn-secondary">View VPS Plans</a>
                    </div>
                </div>
            </footer>
            
            <script src="/static/auth.js"></script>
            <script>
                // Animate live counters
                function animateCounters() {
                    document.querySelectorAll('.live-counter').forEach(counter => {
                        const current = parseInt(counter.textContent.replace(/[^0-9]/g, ''));
                        const increment = Math.floor(Math.random() * 10) + 1;
                        counter.textContent = counter.textContent.replace(/[0-9,]+/, (current + increment).toLocaleString());
                    });
                }
                
                // Animate sync indicators
                function animateSyncIndicators() {
                    document.querySelectorAll('.sync-indicator.pending').forEach(indicator => {
                        if (Math.random() > 0.7) {
                            indicator.className = 'sync-indicator active';
                            indicator.parentElement.querySelector('.device').textContent = 
                                indicator.parentElement.querySelector('.device').textContent.replace('Connecting...', 'Connected');
                        }
                    });
                }
                
                // Run animations
                setInterval(animateCounters, 3000);
                setInterval(animateSyncIndicators, 5000);
                
                // Check authentication state
                const token = localStorage.getItem('gat_token');
                if (token) {
                    fetch('/api/auth/user', {
                        headers: {
                            'Authorization': `Bearer ${token}`
                        }
                    })
                    .then(response => response.json())
                    .then(data => {
                        if (data.user) {
                            document.getElementById('authButtons').classList.add('hidden');
                            document.getElementById('userMenu').classList.remove('hidden');
                            document.getElementById('username').textContent = data.user.username;
                        }
                    });
                }
                
                // Logout functionality
                document.getElementById('logoutBtn')?.addEventListener('click', () => {
                    localStorage.removeItem('gat_token');
                    location.reload();
                });
            </script>
        </body>
        </html>
        """


# Main entry point
async def main():
    """Main function to start the VPS hosting server"""
    import argparse

    # Allow overriding host/port via CLI args or environment variables
    parser = argparse.ArgumentParser(description="GAT VPS Hosting Server")
    parser.add_argument("--host", default=os.environ.get("GAT_VPS_HOST", "0.0.0.0"), help="Host to bind to")
    parser.add_argument("--port", type=int, default=int(os.environ.get("GAT_VPS_PORT", "8080")), help="Port to bind to")
    parser.add_argument("--target-siphon", type=float, default=os.environ.get("GAT_TARGET_SIPHON_PERCENT"), help="Target siphon percent (e.g., 11.33)")
    parser.add_argument("--normalize-siphon", action='store_true', default=os.environ.get("GAT_NORMALIZE_SIPHON", '0').lower() in ('1','true','yes','on'), help="Normalize reported siphon to target percent")
    args = parser.parse_args()

    server = VPSHostingServer(args.host, args.port)
    # Apply CLI normalization options
    if args.target_siphon is not None:
        try:
            server.target_siphon_percent = float(args.target_siphon)
        except Exception:
            pass
    server.normalize_siphon = bool(args.normalize_siphon)

    runner = await server.start_server()
    
    try:
        # Keep the server running
        while True:
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Server shutting down...")
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
