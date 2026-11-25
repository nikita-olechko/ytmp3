from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from web.discover.http import ServiceError, request_json
from web.discover.text import core_title, same_artist, same_song

API = "https://api.deezer.com/search"
THREADS = 8
MAX_TRACKS = 100


@lru_cache(maxsize=2048)
def cover(artist: str, title: str) -> str:
    """Album cover of the song on Deezer (by the same artist, the same title first), or "" if none."""
    try:
        results = request_json(API, {"q": f"{artist} {core_title(title) or title}", "limit": 10}).get("data") or []
    except (ServiceError, AttributeError):
        return ""
    by_artist = [r for r in results if same_artist(artist, (r.get("artist") or {}).get("name", ""))]
    best = next((r for r in by_artist if same_song(artist, title, r["artist"]["name"], r.get("title", ""))),
                by_artist[0] if by_artist else None)
    return ((best or {}).get("album") or {}).get("cover_medium", "")


def covers(tracks: list[dict]) -> list[str]:
    pairs = [((t.get("artist") or "").strip(), (t.get("title") or "").strip()) for t in tracks[:MAX_TRACKS]]
    with ThreadPoolExecutor(THREADS) as pool:
        return list(pool.map(lambda p: cover(*p) if all(p) else "", pairs))
