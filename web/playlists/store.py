import os
import re
from pathlib import Path

from web.discover.song import DISCOVER_DIR

PLAYLISTS_DIR = os.environ.get("PLAYLISTS_DIR") or (str(Path(DISCOVER_DIR).parent / "playlists") if DISCOVER_DIR else "")
EXT = ".m3u8"


class PlaylistError(Exception):
    pass


def enabled() -> bool:
    return bool(PLAYLISTS_DIR) and Path(PLAYLISTS_DIR).is_dir()


def _folder() -> Path:
    return Path(PLAYLISTS_DIR).resolve()


def music_root() -> Path:
    """The music library the playlist entries point into (the playlists folder's parent)."""
    return _folder().parent


def names() -> list[str]:
    return sorted((p.stem for p in _folder().glob(f"*{EXT}") if not p.name.startswith(".")), key=str.casefold)


def _file(name: str) -> Path:
    clean = re.sub(r"\s+", " ", re.sub(r'[\/*?:"<>|\r\n]', " ", name or "")).strip()[:120]
    if not clean or clean.startswith("."):
        raise PlaylistError("Enter a playlist name")
    return _folder() / f"{clean}{EXT}"


def create(name: str) -> str:
    path = _file(name)
    if path.exists():
        raise PlaylistError(f'"{path.stem}" already exists')
    path.write_text(f"#EXTM3U\n#PLAYLIST:{path.stem}\n", encoding="utf-8")
    return path.stem


def add(name: str, song: str) -> bool:
    """Appends a library file (absolute, or relative to the music library) unless the playlist already has it."""
    path = _file(name)
    if not path.is_file():
        raise PlaylistError(f'No playlist "{name}"')
    target = (music_root() / song).resolve()
    if music_root() not in target.parents or not target.is_file():
        raise PlaylistError("Not a file in the music library")
    entry = os.path.relpath(target, _folder()).replace(os.sep, "/")
    text = path.read_text(encoding="utf-8")
    if entry in text.splitlines():
        return False
    with path.open("a", encoding="utf-8") as f:
        f.write(("\n" if text and not text.endswith("\n") else "") + entry + "\n")
    return True
