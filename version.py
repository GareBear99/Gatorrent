#!/usr/bin/env python3

"""
Gatorrent Version Information
© 2024-2026 GareBearEnterprises
"""

# Version information
VERSION_MAJOR = 1
VERSION_MINOR = 0
VERSION_PATCH = 0
VERSION_STAGE = "Alpha"  # Alpha, Beta, RC, Release

# Build version string
VERSION = f"{VERSION_MAJOR}.{VERSION_MINOR}.{VERSION_PATCH}"
VERSION_FULL = f"V{VERSION} {VERSION_STAGE}" if VERSION_STAGE else f"V{VERSION}"

# Application information
APP_NAME = "Gatorrent"
APP_TITLE = f"{APP_NAME} {VERSION_FULL}"
COMPANY_NAME = "GareBearEnterprises"
COPYRIGHT = f"© 2024-2026 {COMPANY_NAME}. All Rights Reserved."

# Build info (can be updated by build scripts)
BUILD_DATE = "2026-12-12"
BUILD_NUMBER = "002"

def get_version_string():
    """Get formatted version string"""
    return VERSION_FULL

def get_full_version_info():
    """Get complete version information"""
    return {
        "version": VERSION,
        "version_full": VERSION_FULL,
        "app_name": APP_NAME,
        "app_title": APP_TITLE,
        "company": COMPANY_NAME,
        "copyright": COPYRIGHT,
        "build_date": BUILD_DATE,
        "build_number": BUILD_NUMBER,
        "stage": VERSION_STAGE
    }

def is_alpha():
    """Check if this is an alpha version"""
    return VERSION_STAGE.lower() == "alpha"

def is_beta():
    """Check if this is a beta version"""
    return VERSION_STAGE.lower() == "beta"

def is_release():
    """Check if this is a release version"""
    return VERSION_STAGE.lower() in ["release", ""] or VERSION_STAGE is None

if __name__ == "__main__":
    print(f"Application: {APP_TITLE}")
    print(f"Version: {VERSION_FULL}")
    print(f"Copyright: {COPYRIGHT}")
    print(f"Build Date: {BUILD_DATE}")
    print(f"Build Number: {BUILD_NUMBER}")