#!/usr/bin/env python3
"""
Test script to verify video playback capabilities in WebEngine
Tests HTML5 video, codec support, and IMDb video functionality
"""

import sys
import os
import time

# Set video-optimized environment variables
os.environ['QT_AUTO_SCREEN_SCALE_FACTOR'] = '1'
os.environ['QT_ENABLE_HIGHDPI_SCALING'] = '1'
os.environ['QTWEBENGINE_DISABLE_SANDBOX'] = '1'
os.environ['QTWEBENGINE_CHROMIUM_FLAGS'] = (
    '--no-sandbox '
    '--disable-gpu '
    '--disable-software-rasterizer '
    '--enable-features=VaapiVideoDecoder '
    '--disable-features=VizDisplayCompositor '
    '--enable-accelerated-video-decode '
    '--enable-gpu-rasterization '
    '--autoplay-policy=no-user-gesture-required '
    '--allow-running-insecure-content '
    '--disable-web-security '
    '--allow-cross-origin-auth-prompt'
)
os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QTWEBENGINE_MEDIA_CODECS'] = 'proprietary'
os.environ['QTWEBENGINE_ENABLE_VIDEO'] = '1'

from PyQt5 import QtWidgets, QtCore
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineSettings, QWebEngineProfile

class VideoTestBrowser(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Gatorrent Video Playback Test")
        self.setGeometry(100, 100, 1200, 800)
        
        # Create central widget and layout
        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        layout = QtWidgets.QVBoxLayout(central_widget)
        
        # Create control buttons
        button_layout = QtWidgets.QHBoxLayout()
        
        self.html5_test_btn = QtWidgets.QPushButton("Test HTML5 Video")
        self.html5_test_btn.clicked.connect(self.test_html5_video)
        button_layout.addWidget(self.html5_test_btn)
        
        self.imdb_test_btn = QtWidgets.QPushButton("Test IMDb")
        self.imdb_test_btn.clicked.connect(self.test_imdb)
        button_layout.addWidget(self.imdb_test_btn)
        
        self.youtube_test_btn = QtWidgets.QPushButton("Test YouTube")
        self.youtube_test_btn.clicked.connect(self.test_youtube)
        button_layout.addWidget(self.youtube_test_btn)
        
        self.codec_test_btn = QtWidgets.QPushButton("Test Codecs")
        self.codec_test_btn.clicked.connect(self.test_codecs)
        button_layout.addWidget(self.codec_test_btn)
        
        layout.addLayout(button_layout)
        
        # Create WebEngine view
        self.setup_webengine()
        layout.addWidget(self.web_view)
        
        # Status bar
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("Ready to test video playback")
        
    def setup_webengine(self):
        """Setup WebEngine with video playback optimizations"""
        # Create WebEngine view
        self.web_view = QWebEngineView()
        
        # Configure profile for video playback
        profile = QWebEngineProfile.defaultProfile()
        settings = profile.settings()
        
        # Enable all video-related features
        settings.setAttribute(QWebEngineSettings.JavascriptEnabled, True)
        settings.setAttribute(QWebEngineSettings.PluginsEnabled, True)
        settings.setAttribute(QWebEngineSettings.AutoLoadImages, True)
        settings.setAttribute(QWebEngineSettings.JavascriptCanOpenWindows, True)
        settings.setAttribute(QWebEngineSettings.LocalStorageEnabled, True)
        settings.setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, False)
        settings.setAttribute(QWebEngineSettings.FullScreenSupportEnabled, True)
        settings.setAttribute(QWebEngineSettings.AllowRunningInsecureContent, True)
        
        # Set modern user agent
        user_agent = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
        profile.setHttpUserAgent(user_agent)
        
        print("WebEngine configured for video playback")
        
    def test_html5_video(self):
        """Test basic HTML5 video playback"""
        self.status_bar.showMessage("Testing HTML5 video...")
        
        html_content = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>HTML5 Video Test</title>
            <style>
                body {
                    font-family: Arial, sans-serif;
                    text-align: center;
                    background: #1a1a2e;
                    color: white;
                    padding: 20px;
                }
                video {
                    max-width: 100%;
                    border: 2px solid #8a2be2;
                    border-radius: 10px;
                }
                h1 { color: #8a2be2; }
                p { margin: 20px 0; }
            </style>
        </head>
        <body>
            <h1>🎬 HTML5 Video Test</h1>
            <p>Testing HTML5 video element with sample video:</p>
            
            <video controls autoplay muted style="width: 600px; height: 400px;">
                <source src="https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4" type="video/mp4">
                <source src="https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.webm" type="video/webm">
                Your browser does not support HTML5 video.
            </video>
            
            <p>If you see a video player above, HTML5 video is working!</p>
            
            <h2>Codec Support Test</h2>
            <div id="codec-results"></div>
            
            <script>
                // Test codec support
                const video = document.createElement('video');
                const codecs = [
                    'video/mp4; codecs="avc1.42E01E"',
                    'video/mp4; codecs="avc1.4D4041"', 
                    'video/webm; codecs="vp8"',
                    'video/webm; codecs="vp9"',
                    'video/ogg; codecs="theora"'
                ];
                
                let results = '<ul>';
                codecs.forEach(codec => {
                    const support = video.canPlayType(codec);
                    const status = support === 'probably' ? '✅' : 
                                 support === 'maybe' ? '⚠️' : '❌';
                    results += `<li>${status} ${codec}: ${support || 'not supported'}</li>`;
                });
                results += '</ul>';
                
                document.getElementById('codec-results').innerHTML = results;
            </script>
        </body>
        </html>
        """
        
        self.web_view.setHtml(html_content)
        
    def test_imdb(self):
        """Test IMDb video functionality"""
        self.status_bar.showMessage("Loading IMDb...")
        
        # Load IMDb with a movie that has trailers
        url = "https://www.imdb.com/title/tt0111161/"  # The Shawshank Redemption
        self.web_view.setUrl(QtCore.QUrl(url))
        
    def test_youtube(self):
        """Test YouTube video"""
        self.status_bar.showMessage("Loading YouTube...")
        
        # Load a short test video
        url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        self.web_view.setUrl(QtCore.QUrl(url))
        
    def test_codecs(self):
        """Test codec information and video capabilities"""
        self.status_bar.showMessage("Testing codec support...")
        
        codec_test_html = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>Video Codec Support Test</title>
            <style>
                body {
                    font-family: Arial, sans-serif;
                    background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
                    color: white;
                    padding: 20px;
                    margin: 0;
                }
                .container {
                    max-width: 800px;
                    margin: 0 auto;
                    background: rgba(0,0,0,0.3);
                    padding: 30px;
                    border-radius: 15px;
                    border: 1px solid #8a2be2;
                }
                h1 { color: #8a2be2; text-align: center; }
                h2 { color: #ffaa00; border-bottom: 2px solid #8a2be2; padding-bottom: 10px; }
                .codec-list {
                    background: rgba(138, 43, 226, 0.1);
                    padding: 15px;
                    border-radius: 8px;
                    margin: 10px 0;
                }
                .supported { color: #4CAF50; }
                .maybe { color: #FF9800; }
                .not-supported { color: #F44336; }
                ul { list-style: none; padding: 0; }
                li { padding: 5px 0; font-size: 14px; }
            </style>
        </head>
        <body>
            <div class="container">
                <h1>🎥 Gatorrent Video Codec Test</h1>
                
                <h2>HTML5 Video Support</h2>
                <div class="codec-list" id="video-codecs"></div>
                
                <h2>HTML5 Audio Support</h2>
                <div class="codec-list" id="audio-codecs"></div>
                
                <h2>Media Source Extensions</h2>
                <div class="codec-list" id="mse-support"></div>
                
                <h2>WebRTC Support</h2>
                <div class="codec-list" id="webrtc-support"></div>
            </div>
            
            <script>
                // Test video codec support
                const video = document.createElement('video');
                const videoCodecs = [
                    'video/mp4; codecs="avc1.42E01E"',
                    'video/mp4; codecs="avc1.4D4041"',
                    'video/mp4; codecs="hev1.1.6.L93.90"',
                    'video/webm; codecs="vp8"',
                    'video/webm; codecs="vp9"',
                    'video/webm; codecs="av01.0.08M.08"',
                    'video/ogg; codecs="theora"'
                ];
                
                let videoResults = '<ul>';
                videoCodecs.forEach(codec => {
                    const support = video.canPlayType(codec);
                    const className = support === 'probably' ? 'supported' : 
                                    support === 'maybe' ? 'maybe' : 'not-supported';
                    const icon = support === 'probably' ? '✅' : 
                               support === 'maybe' ? '⚠️' : '❌';
                    videoResults += `<li class="${className}">${icon} ${codec}: ${support || 'not supported'}</li>`;
                });
                videoResults += '</ul>';
                document.getElementById('video-codecs').innerHTML = videoResults;
                
                // Test audio codec support
                const audio = document.createElement('audio');
                const audioCodecs = [
                    'audio/mpeg',
                    'audio/mp4; codecs="mp4a.40.2"',
                    'audio/ogg; codecs="vorbis"',
                    'audio/webm; codecs="vorbis"',
                    'audio/wav; codecs="1"'
                ];
                
                let audioResults = '<ul>';
                audioCodecs.forEach(codec => {
                    const support = audio.canPlayType(codec);
                    const className = support === 'probably' ? 'supported' : 
                                    support === 'maybe' ? 'maybe' : 'not-supported';
                    const icon = support === 'probably' ? '✅' : 
                               support === 'maybe' ? '⚠️' : '❌';
                    audioResults += `<li class="${className}">${icon} ${codec}: ${support || 'not supported'}</li>`;
                });
                audioResults += '</ul>';
                document.getElementById('audio-codecs').innerHTML = audioResults;
                
                // Test Media Source Extensions
                const mseSupport = window.MediaSource ? '✅ Supported' : '❌ Not supported';
                document.getElementById('mse-support').innerHTML = `<p>${mseSupport}</p>`;
                
                // Test WebRTC
                const webrtcSupport = (window.RTCPeerConnection || window.webkitRTCPeerConnection) ? 
                                    '✅ Supported' : '❌ Not supported';
                document.getElementById('webrtc-support').innerHTML = `<p>${webrtcSupport}</p>`;
            </script>
        </body>
        </html>
        """
        
        self.web_view.setHtml(codec_test_html)

def main():
    print("🎬 Gatorrent Video Playback Test")
    print("=" * 40)
    
    # Set Qt attributes
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_ShareOpenGLContexts, True)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    
    # Create application
    app = QtWidgets.QApplication(sys.argv)
    
    # Create and show test window
    window = VideoTestBrowser()
    window.show()
    
    # Start with codec test
    QtCore.QTimer.singleShot(1000, window.test_codecs)
    
    # Run application
    return app.exec_()

if __name__ == "__main__":
    sys.exit(main())