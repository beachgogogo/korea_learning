"""
Atomic data persistence for korean-learning skill.

Usage:
    python save_data.py <data_type> <json_content>

    data_type: profile | pending-queue | events | session-log
    json_content: JSON string (or @filename to read from file)

Examples:
    python save_data.py profile '{"当前阶段":"阶段一",...}'
    python save_data.py profile @/tmp/new_profile.json

Guarantees:
    1. Old file is backed up to .backups/ before overwriting
    2. Write is atomic: writes to .tmp first, then renames
    3. If anything fails, original file is untouched
    4. Validates JSON before writing
"""
import json
import os
import shutil
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

# ── Config ──────────────────────────────────────────────
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BACKUP_DIR = DATA_DIR / ".backups"
MAX_BACKUPS = 30  # keep last N backups per data type

# Map data_type → filename
FILE_MAP = {
    "profile": "profile.json",
    "pending-queue": "pending-queue.json",
    "events": "events.json",
    "session-log": "session-log.json",
}

# Beijing timezone
TZ = timezone(timedelta(hours=8))


def ensure_dirs():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def now_str():
    return datetime.now(TZ).strftime("%Y-%m-%dT%H:%M:%S+08")


def read_json(path: Path) -> dict:
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def write_json_atomic(path: Path, data: dict):
    """Write JSON atomically: tmp → validate → rename."""
    tmp_path = path.with_suffix(".json.tmp")
    # Write new data to temp file
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    # Validate: read back and parse
    with open(tmp_path, "r", encoding="utf-8") as f:
        json.load(f)  # raises if invalid
    # Atomic rename (works on same filesystem)
    os.replace(tmp_path, path)


def prune_backups(data_type: str):
    """Keep only the last MAX_BACKUPS backups per type."""
    pattern = f"{FILE_MAP[data_type]}-"
    backups = sorted(
        [f for f in os.listdir(BACKUP_DIR) if f.startswith(pattern)],
        reverse=True,
    )
    for old in backups[MAX_BACKUPS:]:
        (BACKUP_DIR / old).unlink()


def backup_existing(target_path: Path, data_type: str):
    """Copy existing file to .backups/ with timestamp."""
    if not target_path.exists():
        return
    ts = now_str().replace(":", "-")  # Windows-safe
    backup_name = f"{FILE_MAP[data_type]}-{ts}.json"
    shutil.copy2(target_path, BACKUP_DIR / backup_name)
    prune_backups(data_type)


def save(data_type: str, content: str):
    """Main entry: backup, validate, atomic write."""
    if data_type not in FILE_MAP:
        print(f"ERROR: unknown data_type '{data_type}'. Must be one of: {list(FILE_MAP.keys())}")
        sys.exit(1)

    # Resolve content (from @file or raw string)
    if content.startswith("@"):
        filepath = Path(content[1:]).expanduser().resolve()
        if not filepath.exists():
            print(f"ERROR: file not found: {filepath}")
            sys.exit(1)
        with open(filepath, "r", encoding="utf-8") as f:
            raw = f.read()
    else:
        raw = content

    # Parse and validate JSON
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"ERROR: invalid JSON: {e}")
        sys.exit(1)

    # Add metadata
    data["_meta"] = {
        "last_updated": now_str(),
        "data_type": data_type,
    }

    target_path = DATA_DIR / FILE_MAP[data_type]

    # Ensure directories exist first
    ensure_dirs()

    # Backup existing
    backup_existing(target_path, data_type)

    # Atomic write
    write_json_atomic(target_path, data)

    print(f"OK: {target_path} ({len(json.dumps(data, ensure_ascii=False))} bytes)")
    print(f"   backup kept in {BACKUP_DIR}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    save(sys.argv[1], sys.argv[2])
