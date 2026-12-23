"""Rattib entry point. "--selftest FOLDER REPORT.json [MODE]" renames and restores a folder through the real window."""
import sys

import ui

if __name__ == "__main__":
    sys.exit(ui.main(sys.argv))
