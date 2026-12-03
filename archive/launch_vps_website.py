#!/usr/bin/env python3
"""
Launch VPS Website Server
Starts the GAT Network VPS website with 11.33% allocation tracking
"""

import asyncio
import aiohttp
from aiohttp import web
import logging
import os
import sys

# Add current directory to path for imports
sys.path.append(os.path.dirname(__file__))

from vps_website_server import VPSWebsiteServer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

async def main():
    """Main server startup function"""
    print("🐊 Starting GAT Network VPS Website Server")
    print("=" * 60)
    
    # Configuration
    host = os.getenv('VPS_HOST', '0.0.0.0')
    port = int(os.getenv('VPS_PORT', '8080'))
    
    print(f"📋 Configuration:")
    print(f"   🌐 Host: {host}")
    print(f"   🔌 Port: {port}")
    print(f"   💰 VPS Allocation: 11.33% of total throughput")
    print(f"   🎨 Theme: Dark purple with enhanced VPS cards")
    
    try:
        # Create and configure server
        logger.info("Initializing VPS website server...")
        server = VPSWebsiteServer(host=host, port=port)
        server.setup_routes()
        
        logger.info("VPS website server initialized successfully")
        print(f"\n✅ Server Features:")
        print(f"   • 11.33% VPS allocation calculated from total client throughput")
        print(f"   • Real-time bandwidth stats with client count")
        print(f"   • Dark purple theme for VPS allocation cards")
        print(f"   • Live stats updates every 3 seconds")
        print(f"   • Download packages for node, wallet, and torrenter")
        print(f"   • WebSocket support for real-time data")
        
        # Start server
        logger.info(f"Starting server on {host}:{port}")
        runner = web.AppRunner(server.app)
        await runner.setup()
        
        site = web.TCPSite(runner, host, port)
        await site.start()
        
        print(f"\n🚀 VPS Website Server is running!")
        print(f"   📍 Main page: http://{host}:{port}/")
        print(f"   📊 Stats page: http://{host}:{port}/stats")
        print(f"   📥 Downloads: http://{host}:{port}/download")
        print(f"   🔌 API endpoint: http://{host}:{port}/api/stats")
        
        print(f"\n🎯 VPS Allocation Information:")
        print(f"   • Each client contributes 0.00178% of their total bandwidth")
        print(f"   • VPS gets 11.33% of each client's 0.00178% contribution")
        print(f"   • Per-client VPS allocation is calculated server-side automatically")
        print(f"   • Total VPS allocation is sum of all client contributions")
        print(f"   • Dark purple cards highlight VPS allocation metrics")
        
        print(f"\n📱 Client Integration:")
        print(f"   • Clients send heartbeat to /api/client/heartbeat")
        print(f"   • Upload/download rates and VPS siphon are tracked")
        print(f"   • Live client count and bandwidth totals displayed")
        
        print(f"\n🎨 UI Features:")
        print(f"   • Enhanced VPS allocation card with gradient background")
        print(f"   • Client stats card shows total upload/download speeds")
        print(f"   • Golden text highlights for VPS allocation values")
        print(f"   • Hover effects and smooth transitions")
        
        print(f"\n🔄 To stop the server, press Ctrl+C")
        print("=" * 60)
        
        # Keep server running
        try:
            while True:
                await asyncio.sleep(3600)  # Sleep for 1 hour
        except KeyboardInterrupt:
            logger.info("Received shutdown signal")
        
        # Cleanup
        logger.info("Shutting down server...")
        await runner.cleanup()
        
    except Exception as e:
        logger.error(f"Failed to start VPS website server: {e}")
        print(f"❌ Server startup failed: {e}")
        return 1
    
    print(f"\n🛑 VPS Website Server stopped")
    return 0

if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print(f"\n\n🛑 Server stopped by user")
        sys.exit(0)
    except Exception as e:
        print(f"\n❌ Unexpected error: {e}")
        sys.exit(1)