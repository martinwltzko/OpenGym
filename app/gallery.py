"""A disk-backed library shared by every browser and both image models."""
import hashlib
from datetime import datetime
from pathlib import Path

from app.paths import MOSS as ROOT
PAGE_SIZE = 24


def scan():
    records = []
    for label, directory in (("MOSS", ROOT.parents[1] / "outputs" / "MOSS"),
                             ("Qwen Image", ROOT.parents[1] / "outputs" / "Qwen-Image")):
        for path in directory.glob("*.png"):
            try:
                stat = path.stat()
                if stat.st_size:
                    records.append((path, label, stat.st_mtime_ns, stat.st_size))
            except OSError:
                continue  # A user may remove an image during the directory scan.
    records.sort(key=lambda r: (r[2], str(r[0])), reverse=True)
    return records


def snapshot(page=1):
    records = scan()
    pages = max(1, (len(records) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(pages, max(1, int(page or 1)))
    start = (page - 1) * PAGE_SIZE
    images = [(str(path), f"{label} · {datetime.fromtimestamp(stamp / 1e9):%d.%m.%Y %H:%M}")
              for path, label, stamp, _ in records[start:start + PAGE_SIZE]]
    counts = {label: sum(r[1] == label for r in records) for label in ("MOSS", "Qwen Image")}
    noun = "image" if len(records) == 1 else "images"
    summary = (f"**{len(records)} saved {noun}** · {counts['MOSS']} MOSS · {counts['Qwen Image']} Qwen Image"
               f"  \nPage {page} of {pages} · Newest first · Updates automatically on all devices.")
    revision = hashlib.sha256(repr(records).encode()).hexdigest()
    return images, summary, page, revision
