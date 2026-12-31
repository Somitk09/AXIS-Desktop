"""Safe 'trash' for the sandbox's bin. Nothing is ever permanently deleted.

Files are MOVED into <projects>/.trash/<timestamp>/ with a manifest, so any throw can be undone.
Hard rules: only regular files, only inside the projects folder (symlinks can't smuggle other
paths in), never anything already in the trash.
"""
import json
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

TRASH_DIR = ".trash"


class TrashError(Exception):
    pass


class TrashBin:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.dir = self.root / TRASH_DIR
        self.manifest = self.dir / "manifest.json"

    # ------------------------------------------------------------- manifest
    def _load(self):
        try:
            return json.loads(self.manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, entries):
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.manifest.with_suffix(".tmp")
        tmp.write_text(json.dumps(entries, indent=1), encoding="utf-8")
        os.replace(tmp, self.manifest)

    def entries(self):
        return [e for e in self._load() if (self.root / e["trashed"]).exists()]

    # ----------------------------------------------------------------- trash
    def trash(self, path):
        src = Path(path)
        if src.is_symlink():
            raise TrashError("won't trash a symlink")
        src = src.resolve()
        if not src.is_file():
            raise TrashError("only files can be thrown away")
        if self.root not in src.parents:
            raise TrashError("AXIS only trashes files inside your projects folder")
        if self.dir in src.parents:
            raise TrashError("already in the trash")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        dest_dir = self.dir / stamp
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        n = 2
        while dest.exists():
            dest = dest_dir / f"{src.stem}-{n}{src.suffix}"
            n += 1
        shutil.move(str(src), str(dest))
        entry = {"id": uuid.uuid4().hex[:8], "original": str(src.relative_to(self.root)),
                 "trashed": str(dest.relative_to(self.root)), "when": datetime.now().isoformat(timespec="seconds")}
        entries = self._load()
        entries.append(entry)
        self._save(entries)
        return entry

    # --------------------------------------------------------------- restore
    def restore(self, entry_id=None):
        """Put a file back (the most recent one by default). Never overwrites: a taken name gets -restored."""
        entries = self.entries()
        if not entries:
            raise TrashError("the trash is empty")
        entry = next((e for e in entries if e["id"] == entry_id), None) if entry_id else entries[-1]
        if entry is None:
            raise TrashError("no such item in the trash")
        src = self.root / entry["trashed"]
        dest = self.root / entry["original"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest = dest.with_name(f"{dest.stem}-restored{dest.suffix}")
        shutil.move(str(src), str(dest))
        remaining = [e for e in self._load() if e["id"] != entry["id"]]
        self._save(remaining)
        try:
            src.parent.rmdir()  # drop the now-empty timestamp folder
        except OSError:
            pass
        return dest
