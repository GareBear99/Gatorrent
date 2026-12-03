#!/usr/bin/env python3
"""
Gatorrent WebEngine Diagnostic Test Script
This script performs comprehensive testing to identify WebEngine issues
"""

import sys
import os
import subprocess
import platform
import traceback

print("=" * 60)
print("GATORRENT WEBENGINE DIAGNOSTIC TEST")
print("=" * 60)

def test_environment():
    """Test the basic environment"""
    print("\n1. ENVIRONMENT CHECK")
    print("-" * 30)
    
    print(f"Python version: {sys.version}")
    print(f"Python executable: {sys.executable}")
    print(f"Platform: {platform.platform()}")
    print(f"macOS version: {platform.mac_ver()[0]}")
    print(f"Architecture: {platform.machine()}")
    
    # Check conda environment
    if 'conda' in sys.executable.lower():
        conda_env = os.environ.get('CONDA_DEFAULT_ENV', 'unknown')
        print(f"Conda environment: {conda_env}")
    else:
        print("Not using conda")

def test_qt_packages():
    """Test Qt package availability"""
    print("\n2. QT PACKAGE AVAILABILITY")
    print("-" * 30)
    
    packages = [
        'PyQt5',
        'PyQt5.QtCore',
        'PyQt5.QtWidgets', 
        'PyQt5.QtWebEngineCore',
        'PyQt5.QtWebEngineWidgets'
    ]
    
    results = {}
    for package in packages:
        try:
            __import__(package)
            print(f"✅ {package}")
            results[package] = True
        except ImportError as e:
            print(f"❌ {package}: {e}")
            results[package] = False
    
    return results

def test_environment_variables():
    """Test and set environment variables"""
    print("\n3. ENVIRONMENT VARIABLES")
    print("-" * 30)
    
    # Set WebEngine environment variables
    env_vars = {
        'QT_AUTO_SCREEN_SCALE_FACTOR': '1',
        'QT_ENABLE_HIGHDPI_SCALING': '1',
        'QTWEBENGINE_DISABLE_SANDBOX': '1',
        'QTWEBENGINE_CHROMIUM_FLAGS': '--no-sandbox --disable-gpu --disable-software-rasterizer',
        'QT_QUICK_BACKEND': 'software'
    }
    
    for var, value in env_vars.items():
        os.environ[var] = value
        print(f"✅ Set {var}={value}")

def test_basic_qt_app():
    """Test basic Qt application creation"""
    print("\n4. BASIC QT APPLICATION TEST")
    print("-" * 30)
    
    try:
        from PyQt5 import QtWidgets, QtCore
        
        # Set Qt attributes
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_ShareOpenGLContexts, True)
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
        print("✅ Qt attributes set")
        
        # Create application
        app = QtWidgets.QApplication.instance()
        if app is None:
            app = QtWidgets.QApplication([])
        print("✅ QApplication created")
        
        # Test basic widget
        widget = QtWidgets.QWidget()
        widget.setWindowTitle("Qt Test")
        print("✅ Basic Qt widget created")
        
        return app
        
    except Exception as e:
        print(f"❌ Qt application test failed: {e}")
        traceback.print_exc()
        return None

def test_webengine_import():
    """Test WebEngine import in detail"""
    print("\n5. WEBENGINE IMPORT TEST")
    print("-" * 30)
    
    try:
        print("Testing PyQt5.QtWebEngineCore...")
        import PyQt5.QtWebEngineCore
        print("✅ QtWebEngineCore imported")
        
        print("Testing PyQt5.QtWebEngineWidgets...")
        from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEngineProfile, QWebEngineSettings
        print("✅ QtWebEngineWidgets imported with all classes")
        
        return True
        
    except ImportError as e:
        print(f"❌ WebEngine import failed: {e}")
        return False
    except Exception as e:
        print(f"❌ WebEngine import error: {e}")
        traceback.print_exc()
        return False

def test_webengine_widget_creation(app):
    """Test WebEngine widget creation"""
    print("\n6. WEBENGINE WIDGET CREATION TEST")
    print("-" * 30)
    
    if app is None:
        print("❌ No Qt application available")
        return False
    
    try:
        from PyQt5.QtWebEngineWidgets import QWebEngineView
        
        print("Creating QWebEngineView...")
        web_view = QWebEngineView()
        print("✅ QWebEngineView created successfully")
        
        # Test setting HTML
        print("Testing HTML content...")
        test_html = "<html><body><h1>Test</h1></body></html>"
        web_view.setHtml(test_html)
        print("✅ HTML content set")
        
        # Test showing (this is where crashes often happen)
        print("Testing widget show (this may cause crashes)...")
        web_view.resize(400, 300)
        web_view.show()
        print("✅ Widget shown successfully")
        
        # Clean up
        web_view.close()
        web_view = None
        print("✅ Widget cleaned up")
        
        return True
        
    except Exception as e:
        print(f"❌ WebEngine widget creation failed: {e}")
        traceback.print_exc()
        return False

def test_main_module():
    """Test the main module WebEngine detection"""
    print("\n7. MAIN MODULE TEST")
    print("-" * 30)
    
    try:
        import Main
        print("✅ Main module imported")
        
        webengine_available = getattr(Main, 'WEBENGINE_AVAILABLE', False)
        print(f"Main.WEBENGINE_AVAILABLE = {webengine_available}")
        
        return webengine_available
        
    except Exception as e:
        print(f"❌ Main module test failed: {e}")
        traceback.print_exc()
        return False

def run_all_tests():
    """Run all diagnostic tests"""
    test_environment()
    
    # Test Qt packages
    qt_results = test_qt_packages()
    if not all(qt_results.values()):
        print("\n❌ CRITICAL: Missing Qt packages - cannot proceed")
        return False
    
    # Set environment variables
    test_environment_variables()
    
    # Test Qt application
    app = test_basic_qt_app()
    if app is None:
        print("\n❌ CRITICAL: Cannot create Qt application")
        return False
    
    # Test WebEngine import
    webengine_import_ok = test_webengine_import()
    if not webengine_import_ok:
        print("\n❌ CRITICAL: WebEngine import failed")
        return False
    
    # Test WebEngine widget creation
    webengine_widget_ok = test_webengine_widget_creation(app)
    
    # Test main module
    main_webengine_ok = test_main_module()
    
    # Summary
    print("\n" + "=" * 60)
    print("DIAGNOSTIC SUMMARY")
    print("=" * 60)
    
    print(f"Qt packages available: {all(qt_results.values())}")
    print(f"WebEngine imports: {webengine_import_ok}")
    print(f"WebEngine widget creation: {webengine_widget_ok}")
    print(f"Main module WebEngine: {main_webengine_ok}")
    
    if webengine_widget_ok and main_webengine_ok:
        print("\n✅ SUCCESS: WebEngine should work in Gatorrent!")
    else:
        print("\n❌ ISSUES DETECTED:")
        if not webengine_widget_ok:
            print("  - WebEngine widget creation failed (likely crashes)")
        if not main_webengine_ok:
            print("  - Main module WebEngine detection failed")
        
        print("\nPOSSIBLE SOLUTIONS:")
        print("1. Try launching with: QTWEBENGINE_DISABLE_SANDBOX=1 python3 main.py")
        print("2. Use the fallback browser (already has logo background)")
        print("3. Update to newer macOS version if possible")
    
    return webengine_widget_ok and main_webengine_ok

if __name__ == "__main__":
    try:
        success = run_all_tests()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\nTest interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nUnexpected error: {e}")
        traceback.print_exc()
        sys.exit(1)