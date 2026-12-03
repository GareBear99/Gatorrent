#!/usr/bin/env python3
"""
Smart Dependency Installer for Gatorrent
Supports multiple package managers with OS-specific fallbacks:
- macOS: conda, brew, pip, pipx
- Windows: conda, choco, pip, pipx
- Linux: conda, apt/dnf/pacman, pip, pipx
- Raspberry Pi: conda, apt, pip
"""

import sys
import subprocess
import platform
import shutil
import os
from typing import Tuple, Dict, List, Optional, Callable
from dataclasses import dataclass


@dataclass
class PackageInfo:
    """Package information with platform-specific installation names"""
    name: str
    import_name: str
    pip_name: str
    conda_name: Optional[str] = None
    brew_name: Optional[str] = None
    choco_name: Optional[str] = None
    apt_name: Optional[str] = None
    dnf_name: Optional[str] = None
    pacman_name: Optional[str] = None
    is_binary: bool = False
    critical: bool = False
    version_check_cmd: Optional[List[str]] = None
    macos_catalina_safe: bool = True  # Flag for macOS Catalina compatibility


class PackageManager:
    """Base class for package managers"""
    def __init__(self, name: str, check_cmd: str):
        self.name = name
        self.check_cmd = check_cmd
        self._available = None
    
    def is_available(self) -> bool:
        """Check if package manager is available"""
        if self._available is None:
            self._available = shutil.which(self.check_cmd) is not None
        return self._available
    
    def install(self, package_name: str, timeout: int = 120) -> Tuple[bool, str]:
        """Install a package - to be implemented by subclasses"""
        raise NotImplementedError


class CondaManager(PackageManager):
    def __init__(self):
        super().__init__("conda", "conda")
    
    def install(self, package_name: str, timeout: int = 120) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["conda", "install", "-c", "conda-forge", "-y", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via conda: {package_name}"
            else:
                return False, f"conda install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"conda install timeout for {package_name}"
        except Exception as e:
            return False, f"conda error: {str(e)}"


class BrewManager(PackageManager):
    def __init__(self):
        super().__init__("brew", "brew")
    
    def install(self, package_name: str, timeout: int = 180) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["brew", "install", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via brew: {package_name}"
            else:
                return False, f"brew install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"brew install timeout for {package_name}"
        except Exception as e:
            return False, f"brew error: {str(e)}"


class ChocoManager(PackageManager):
    def __init__(self):
        super().__init__("choco", "choco")
    
    def install(self, package_name: str, timeout: int = 180) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["choco", "install", package_name, "-y"],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via choco: {package_name}"
            else:
                return False, f"choco install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"choco install timeout for {package_name}"
        except Exception as e:
            return False, f"choco error: {str(e)}"


class AptManager(PackageManager):
    def __init__(self):
        super().__init__("apt", "apt-get")
    
    def install(self, package_name: str, timeout: int = 180) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["sudo", "apt-get", "install", "-y", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via apt: {package_name}"
            else:
                return False, f"apt install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"apt install timeout for {package_name}"
        except Exception as e:
            return False, f"apt error: {str(e)}"


class DnfManager(PackageManager):
    def __init__(self):
        super().__init__("dnf", "dnf")
    
    def install(self, package_name: str, timeout: int = 180) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["sudo", "dnf", "install", "-y", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via dnf: {package_name}"
            else:
                return False, f"dnf install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"dnf install timeout for {package_name}"
        except Exception as e:
            return False, f"dnf error: {str(e)}"


class PacmanManager(PackageManager):
    def __init__(self):
        super().__init__("pacman", "pacman")
    
    def install(self, package_name: str, timeout: int = 180) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["sudo", "pacman", "-S", "--noconfirm", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via pacman: {package_name}"
            else:
                return False, f"pacman install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"pacman install timeout for {package_name}"
        except Exception as e:
            return False, f"pacman error: {str(e)}"


class PipManager(PackageManager):
    def __init__(self):
        super().__init__("pip", "pip")
    
    def install(self, package_name: str, timeout: int = 120) -> Tuple[bool, str]:
        try:
            # Try regular pip first
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via pip: {package_name}"
            
            # Try pip --user for permission issues
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", "--user", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via pip --user: {package_name}"
            
            return False, f"pip install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"pip install timeout for {package_name}"
        except Exception as e:
            return False, f"pip error: {str(e)}"


class PipxManager(PackageManager):
    def __init__(self):
        super().__init__("pipx", "pipx")
    
    def install(self, package_name: str, timeout: int = 120) -> Tuple[bool, str]:
        try:
            result = subprocess.run(
                ["pipx", "install", package_name],
                capture_output=True, text=True, timeout=timeout
            )
            if result.returncode == 0:
                return True, f"✅ Installed via pipx: {package_name}"
            else:
                return False, f"pipx install failed: {result.stderr[:200]}"
        except subprocess.TimeoutExpired:
            return False, f"pipx install timeout for {package_name}"
        except Exception as e:
            return False, f"pipx error: {str(e)}"


class SmartDependencyInstaller:
    """
    Smart dependency installer with OS-specific package manager fallbacks
    """
    
    def __init__(self, progress_callback: Optional[Callable[[str, str], None]] = None):
        """
        Args:
            progress_callback: Function to call with (status, detail) messages
        """
        self.progress_callback = progress_callback
        self.platform_info = self._detect_platform()
        self.package_managers = self._initialize_package_managers()
        self.installed_packages = []
        self.failed_packages = []
    
    def _detect_platform(self) -> Dict[str, any]:
        """Detect platform and version information"""
        system = platform.system().lower()
        release = platform.release()
        
        info = {
            'system': system,
            'release': release,
            'is_macos': system == 'darwin',
            'is_windows': system == 'windows',
            'is_linux': system == 'linux',
            'is_raspberry_pi': False,
            'macos_version': None,
            'is_catalina_or_older': False
        }
        
        # Detect Raspberry Pi
        if info['is_linux']:
            try:
                with open('/proc/cpuinfo', 'r') as f:
                    if 'raspberry pi' in f.read().lower():
                        info['is_raspberry_pi'] = True
            except:
                pass
        
        # Detect macOS version
        if info['is_macos']:
            try:
                macos_ver = platform.mac_ver()[0]
                info['macos_version'] = macos_ver
                # Catalina is 10.15, check if <= 10.15
                major, minor = map(int, macos_ver.split('.')[:2])
                if major == 10 and minor <= 15:
                    info['is_catalina_or_older'] = True
            except:
                pass
        
        return info
    
    def _initialize_package_managers(self) -> List[PackageManager]:
        """Initialize available package managers based on platform"""
        managers = []
        
        # Universal managers
        managers.append(PipManager())
        
        # Conda (check first as it's cross-platform)
        managers.insert(0, CondaManager())  # Prefer conda if available
        
        if self.platform_info['is_macos']:
            managers.append(BrewManager())
            managers.append(PipxManager())
        
        elif self.platform_info['is_windows']:
            managers.append(ChocoManager())
            managers.append(PipxManager())
        
        elif self.platform_info['is_linux']:
            # Check which Linux package manager is available
            if shutil.which('apt-get'):
                managers.append(AptManager())
            elif shutil.which('dnf'):
                managers.append(DnfManager())
            elif shutil.which('pacman'):
                managers.append(PacmanManager())
            
            managers.append(PipxManager())
        
        return managers
    
    def _report_progress(self, status: str, detail: str):
        """Report progress if callback is provided"""
        if self.progress_callback:
            self.progress_callback(status, detail)
        else:
            print(f"{status}: {detail}")
    
    def install_package(self, package: PackageInfo) -> Tuple[bool, str]:
        """
        Install a package using appropriate package manager with fallbacks
        Returns: (success, message)
        """
        # Check if already installed
        if not package.is_binary:
            try:
                __import__(package.import_name)
                return True, f"✅ {package.name} already installed"
            except ImportError:
                pass
        else:
            if package.version_check_cmd:
                try:
                    result = subprocess.run(
                        package.version_check_cmd,
                        capture_output=True, timeout=5
                    )
                    if result.returncode == 0:
                        return True, f"✅ {package.name} already installed"
                except:
                    pass
        
        # Check macOS Catalina compatibility
        if self.platform_info['is_catalina_or_older'] and not package.macos_catalina_safe:
            return False, f"⚠️ {package.name} not compatible with macOS Catalina or older"
        
        # Try package managers in priority order
        errors = []
        
        for manager in self.package_managers:
            if not manager.is_available():
                continue
            
            # Get the appropriate package name for this manager
            pkg_name = self._get_package_name_for_manager(package, manager)
            if not pkg_name:
                continue
            
            self._report_progress(
                f"Installing {package.name}...",
                f"Trying {manager.name}..."
            )
            
            success, message = manager.install(pkg_name)
            
            if success:
                self.installed_packages.append(package.name)
                return True, message
            else:
                errors.append(f"{manager.name}: {message}")
        
        # All managers failed
        self.failed_packages.append(package.name)
        error_summary = " | ".join(errors) if errors else "No suitable package manager found"
        return False, f"❌ Failed to install {package.name}: {error_summary}"
    
    def _get_package_name_for_manager(self, package: PackageInfo, manager: PackageManager) -> Optional[str]:
        """Get the appropriate package name for a specific package manager"""
        if isinstance(manager, CondaManager):
            return package.conda_name or package.pip_name
        elif isinstance(manager, BrewManager):
            return package.brew_name
        elif isinstance(manager, ChocoManager):
            return package.choco_name
        elif isinstance(manager, AptManager):
            return package.apt_name
        elif isinstance(manager, DnfManager):
            return package.dnf_name
        elif isinstance(manager, PacmanManager):
            return package.pacman_name
        elif isinstance(manager, (PipManager, PipxManager)):
            return package.pip_name
        return None
    
    def install_multiple(self, packages: List[PackageInfo]) -> Dict[str, any]:
        """
        Install multiple packages and return summary
        Returns: Dict with 'installed', 'failed', and 'already_installed' lists
        """
        results = {
            'installed': [],
            'failed': [],
            'already_installed': []
        }
        
        for i, package in enumerate(packages):
            self._report_progress(
                f"Installing packages ({i+1}/{len(packages)})",
                f"Installing {package.name}..."
            )
            
            success, message = self.install_package(package)
            
            if success:
                if "already installed" in message:
                    results['already_installed'].append(package.name)
                else:
                    results['installed'].append(package.name)
            else:
                results['failed'].append({
                    'name': package.name,
                    'error': message
                })
        
        return results
    
    def get_system_info(self) -> str:
        """Get formatted system information"""
        info = self.platform_info
        lines = [
            f"System: {info['system'].title()}",
            f"Release: {info['release']}"
        ]
        
        if info['is_macos'] and info['macos_version']:
            lines.append(f"macOS Version: {info['macos_version']}")
            if info['is_catalina_or_older']:
                lines.append("⚠️ macOS Catalina or older detected")
        
        if info['is_raspberry_pi']:
            lines.append("Platform: Raspberry Pi")
        
        available_managers = [m.name for m in self.package_managers if m.is_available()]
        lines.append(f"Available package managers: {', '.join(available_managers)}")
        
        return "\n".join(lines)


# Default package definitions with OS-specific names
DEFAULT_PACKAGES = [
    PackageInfo(
        name="PyQt5",
        import_name="PyQt5.QtWidgets",
        pip_name="PyQt5",
        conda_name="pyqt",
        brew_name="pyqt@5",
        apt_name="python3-pyqt5",
        dnf_name="python3-qt5",
        pacman_name="python-pyqt5",
        critical=True,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="libtorrent",
        import_name="libtorrent",
        pip_name="libtorrent",
        conda_name="libtorrent",
        brew_name="libtorrent-rasterbar",
        apt_name="python3-libtorrent",
        dnf_name="python3-libtorrent",
        pacman_name="python-libtorrent",
        critical=True,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="VLC Python",
        import_name="vlc",
        pip_name="python-vlc",
        conda_name="python-vlc",
        brew_name="python-vlc",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="Requests",
        import_name="requests",
        pip_name="requests",
        conda_name="requests",
        critical=True,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="PyQtWebEngine",
        import_name="PyQt5.QtWebEngineWidgets",
        pip_name="PyQtWebEngine",
        conda_name="pyqtwebengine",
        apt_name="python3-pyqt5.qtwebengine",
        critical=False,
        macos_catalina_safe=False  # May have issues on Catalina
    ),
    PackageInfo(
        name="yt-dlp",
        import_name="yt_dlp",
        pip_name="yt-dlp",
        conda_name="yt-dlp",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="Pillow",
        import_name="PIL",
        pip_name="Pillow",
        conda_name="pillow",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="QR Code",
        import_name="qrcode",
        pip_name="qrcode[pil]",
        conda_name="qrcode",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="Flask",
        import_name="flask",
        pip_name="Flask",
        conda_name="flask",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="Watchdog",
        import_name="watchdog",
        pip_name="watchdog",
        conda_name="watchdog",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="Cryptography",
        import_name="cryptography",
        pip_name="cryptography",
        conda_name="cryptography",
        critical=False,
        macos_catalina_safe=True
    ),
    PackageInfo(
        name="WebSocket Client",
        import_name="websocket",
        pip_name="websocket-client",
        conda_name="websocket-client",
        critical=False,
        macos_catalina_safe=True
    ),
]


if __name__ == "__main__":
    # Test the installer
    installer = SmartDependencyInstaller()
    print("System Information:")
    print(installer.get_system_info())
    print("\n" + "="*50 + "\n")
