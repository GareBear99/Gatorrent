#!/usr/bin/env python3
"""
Demo script to show how the optional dependency prompting works in Gatorrent
This simulates the behavior when optional dependencies are missing
"""

import sys
import subprocess

def simulate_missing_optional_deps():
    """Simulate what happens when optional dependencies are missing"""
    
    print("🔍 Checking dependencies...")
    print()
    
    # Simulate all required dependencies being OK
    required_packages = ['libtorrent', 'vlc', 'PyQt5', 'requests']
    for package in required_packages:
        print(f"✅ {package} - OK")
    
    print()
    
    # Simulate some optional dependencies being missing
    missing_optional = [
        ('flask', 'Flask'),
        ('some_fictional_package', 'some-fictional-package'),  
        ('another_missing_pkg', 'another-missing-pkg')
    ]
    
    # Show what would be missing
    for package, pip_name in missing_optional:
        print(f"⚠️  {package} - MISSING (optional)")
    
    print()
    print("=" * 60)
    print()
    
    # This is what the app would show
    print("⚠️  Optional dependencies are missing:")
    print("These provide additional features but are not required:")
    for package, pip_name in missing_optional:
        print(f"  - {package} (Optional): pip install {pip_name}")
    
    print()
    
    # Simulate the prompt
    try:
        response = input("❓ Would you like to install optional dependencies? (y/N): ").strip().lower()
        
        if response in ['y', 'yes']:
            print()
            print("📦 Installing optional dependencies...")
            for package, pip_name in missing_optional:
                print(f"  Installing {package} (Optional)...")
                # In real app, this would run: pip install {pip_name}
            print("✅ Successfully installed optional dependencies!")
            print()
            print("🔄 Please restart the application to use the new dependencies.")
            
        else:
            print()
            print("⏭️  Skipping optional dependencies. You can install them later if needed:")
            for package, pip_name in missing_optional:
                print(f"  pip install {pip_name}")
                
    except (EOFError, KeyboardInterrupt):
        print()
        print("⏭️  Skipping optional dependencies installation.")
    
    print()
    print("✅ Continuing with application startup...")
    print()
    print("Note: This is just a simulation. In the real app:")
    print("• Required dependencies are installed automatically without prompting")
    print("• Optional dependencies show this prompt with clear (Optional) labels") 
    print("• User has full control over optional dependency installation")
    print("• The app works fine without optional dependencies")

if __name__ == "__main__":
    print("Gatorrent Dependency Checker Demo")
    print("=" * 60)
    print("This demonstrates the new optional dependency prompting behavior")
    print()
    simulate_missing_optional_deps()