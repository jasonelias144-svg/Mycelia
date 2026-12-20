"""Run the Bricks' tests as DeepSeek wrote them: from bricks/, which they import
each other from, and with a backend that draws without a display."""
import os
import sys

os.environ.setdefault("MPLBACKEND", "Agg")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "bricks"))
