"""Entry point installed in a root-owned directory and invoked by isolated Python."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nitronative.bus import main

main()
