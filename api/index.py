"""Vercel entry point: serves the Part IV Flask application as a Python serverless function."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part4"))

from eda_app.web import app  # noqa: E402,F401
