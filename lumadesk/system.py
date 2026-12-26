"""Picks the parts that differ between Windows and macOS. Both modules offer the same names."""
import sys

if sys.platform == "darwin":
    from .system_mac import RIVALS, autostart, close_program, prepare, rivals, run_ui, show_running, show_window
else:
    from .system_win import RIVALS, autostart, close_program, prepare, rivals, run_ui, show_running, show_window
