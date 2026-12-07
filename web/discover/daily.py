"""The Daily Discover playlist (written each morning on the NAS) and keeping songs from it."""
import os
from pathlib import Path

from web.discover.song import DISCOVER_DIR
from web.playlists import store

NAME = "Discover"


class DailyError(Exception):
    pass


def _playlist() -> Path:
    return Path(store.PLAYLISTS_DIR) / f"{NAME}{store.EXT}"


def enabled() -> bool:
    return bool(DISCOVER_DIR) and store.enabled() and _playlist().is_file()


def _entries() -> list[str]:
    return [line.strip() for line in _playlist().read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")]


def _resolve(entry: str) -> Path:
    return (_playlist().parent / entry).resolve()


def tracks() -> list[dict]:
    """Today's songs, named after their "Artist - Title" file names."""
    found = []
    for entry in _entries():
        path = _resolve(entry)
        if path.is_file():
            artist, _, title = path.stem.partition(" - ")
            found.append({"entry": entry, "artist": artist if title else "", "title": title or path.stem,
                          "name": path.stem})
    return found


def keep(entry: str) -> Path:
    """Moves the song to DISCOVER_DIR and takes it off the playlist, so the next morning's clean-up leaves it."""
    if entry not in _entries():
        raise DailyError("Not a song in today's Discover playlist")
    source = _resolve(entry)
    if not source.is_file():
        raise DailyError("The file is gone")
    dest = Path(DISCOVER_DIR) / source.name
    n = 2
    while dest.exists():
        dest = Path(DISCOVER_DIR) / f"{source.stem} ({n}){source.suffix}"
        n += 1
    os.replace(source, dest)
    lines = _playlist().read_text(encoding="utf-8").splitlines()
    tmp = _playlist().with_suffix(".tmp")
    tmp.write_text("".join(f"{line}\n" for line in lines if line.strip() != entry), encoding="utf-8")
    os.replace(tmp, _playlist())
    return dest
