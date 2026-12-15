from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

files = sorted(p.name for p in DATA_DIR.iterdir() if p.is_file())
print(f"Total files in data/: {len(files)}")
for name in files:
    print(" -", name)