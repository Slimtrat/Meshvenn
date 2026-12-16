"""Reuse the actual imported-GLB head studio for the distinct porcelain recipe."""

from pathlib import Path
import runpy

runpy.run_path(str(Path(__file__).with_name("head_render.py")), run_name="__main__")
