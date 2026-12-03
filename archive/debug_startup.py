#!/usr/bin/env python3
"""
Debug wrapper to track where Gatorrent gets stuck during startup
"""
import sys
import time

print(f"[DEBUG] {time.time()}: Starting debug_startup.py")

# Monkey-patch QtWidgets.QApplication to track when it's created
original_qapp_init = None

def track_qapp_init(self, *args, **kwargs):
    print(f"[DEBUG] {time.time()}: QApplication.__init__ called")
    result = original_qapp_init(self, *args, **kwargs)
    print(f"[DEBUG] {time.time()}: QApplication.__init__ completed")
    return result

# Track imports
print(f"[DEBUG] {time.time()}: Importing PyQt5.QtWidgets")
from PyQt5 import QtWidgets
print(f"[DEBUG] {time.time()}: PyQt5.QtWidgets imported")

original_qapp_init = QtWidgets.QApplication.__init__
QtWidgets.QApplication.__init__ = track_qapp_init

print(f"[DEBUG] {time.time()}: Setting up Main module import")

# Now import and run Main
print(f"[DEBUG] {time.time()}: About to import Main")
import Main
print(f"[DEBUG] {time.time()}: Main imported successfully")
