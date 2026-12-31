"""Launch the AXIS desktop app:  python3 axis_gui.py   (same as: python3 -m gui)"""
import sys

from gui.app import main

if __name__ == "__main__":
    sys.exit(main())
