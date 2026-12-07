from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from web.discover.http import ServiceError, request_json
from web.discover.text import core_title, same_artist, same_song

API = "https://api.deezer.com/search"
ARTIST = "https://api.deezer.com/artist/"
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


def _artist_id(artist: str) -> int | None:
    rows = request_json(API + "/artist", {"q": artist, "limit": 5}).get("data") or []
    return next((r["id"] for r in rows if same_artist(artist, r.get("name", ""))), None)


def _track(row: dict, match: float) -> dict:
    album = row.get("album") or {}
    return {
        "artist": (row.get("artist") or {}).get("name", ""),
        "title": row.get("title", ""),
        "match": round(match, 3),
        "duration": row.get("duration") or None,
        "url": row.get("link", ""),
        "image": album.get("cover_medium", ""),
    }


def similar_tracks(artist: str, limit: int = 40) -> list[dict]:
    """Songs by other artists from Deezer's radio for the artist, then top songs of its related artists."""
    artist_id = _artist_id(artist)
    if artist_id is None:
        return []
    rows = (request_json(f"{ARTIST}{artist_id}/radio", {"limit": 100}) or {}).get("data") or []
    rows = [r for r in rows if not same_artist(artist, (r.get("artist") or {}).get("name", ""))]
    if len(rows) < limit:
        related = (request_json(f"{ARTIST}{artist_id}/related", {"limit": 20}) or {}).get("data") or []
        with ThreadPoolExecutor(THREADS) as pool:
            tops = pool.map(lambda a: (request_json(f"{ARTIST}{a['id']}/top", {"limit": 2}) or {}).get("data") or [],
                            related)
        rows += [r for top in tops for r in top]
    rows = rows[:limit]
    return [_track(r, 1 - i / len(rows)) for i, r in enumerate(rows)]
