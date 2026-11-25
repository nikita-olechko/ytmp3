import hashlib
import os
import secrets

from web.discover.http import ServiceError, request_json
from web.discover.text import core_title, same_song

URL = os.environ.get("NAVIDROME_URL", "").rstrip("/")
USER = os.environ.get("NAVIDROME_USER", "")
PASSWORD = os.environ.get("NAVIDROME_PASSWORD", "")
SKIPPED_FOLDERS = ("Albums/", "Explo/")
_token = ""


def enabled() -> bool:
    return bool(URL and USER and PASSWORD)


def _call(method: str, **params) -> dict:
    salt = secrets.token_hex(8)
    auth = {"u": USER, "s": salt, "t": hashlib.md5((PASSWORD + salt).encode()).hexdigest(),
            "v": "1.16.1", "c": "ytmp3", "f": "json"}
    reply = request_json(f"{URL}/rest/{method}", {**auth, **params})["subsonic-response"]
    if reply.get("status") != "ok":
        raise ServiceError(f"Navidrome: {(reply.get('error') or {}).get('message', 'request failed')}")
    return reply


def now_playing() -> list[dict]:
    entries = _call("getNowPlaying").get("nowPlaying", {}).get("entry", [])
    return [{"artist": e.get("artist", ""), "title": e.get("title", ""), "album": e.get("album", ""),
             "user": e.get("username", ""), "minutes_ago": e.get("minutesAgo", 0)} for e in entries]


def has_song(artist: str, title: str) -> bool:
    songs = _call("search3", query=title, songCount=25, artistCount=0, albumCount=0).get("searchResult3", {}).get("song", [])
    return any(same_song(artist, title, s.get("artist", ""), s.get("title", "")) for s in songs)


def start_scan() -> None:
    _call("startScan")


def _native(path: str, params: dict):
    """Navidrome's own API, which (unlike Subsonic) reports real file paths."""
    global _token
    for retry in (False, True):
        if not _token:
            _token = request_json(f"{URL}/auth/login", method="POST", body={"username": USER, "password": PASSWORD})["token"]
        try:
            return request_json(f"{URL}/api/{path}", params, headers={"x-nd-authorization": f"Bearer {_token}"})
        except ServiceError as e:
            if retry or " returned 401" not in str(e):
                raise
            _token = ""


def song_file(artist: str, title: str) -> str | None:
    """The library file of a song (relative to the library), preferring Lidarr's copy and FLAC."""
    songs = _native("song", {"title": core_title(title) or title, "_start": 0, "_end": 50}) or []
    found = [s for s in songs if not s.get("missing") and not s.get("path", "").startswith(SKIPPED_FOLDERS)
             and same_song(artist, title, s.get("artist", ""), s.get("title", ""))]
    if not found:
        return None
    return min(found, key=lambda s: (not s["path"].startswith("Library/"), s.get("suffix") != "flac"))["path"]
