"""Local-only model assets. No runtime downloads or requests."""
from pathlib import Path
import sys


def model_root(name):
    roots = [Path(getattr(sys, '_MEIPASS', Path(sys.executable).parent)), Path(sys.executable).parent] if getattr(sys, 'frozen', False) else [Path(__file__).resolve().parents[1] / 'dist']
    for root in roots:
        candidate = root / 'models' / name
        if candidate.is_dir(): return candidate
    raise FileNotFoundError('Install Bob with the optional local model assets: '+name)
