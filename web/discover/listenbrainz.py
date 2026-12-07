"""Song lookups and similar songs from ListenBrainz's public (token-free) Labs and LB Radio APIs."""
import re

from web.discover.http import ServiceError, request_json
from web.discover.text import same_artist, same_song

LABS = "https://labs.api.listenbrainz.org"
RADIO = "https://api.listenbrainz.org/1/lb-radio/artist/"
SIMILAR_RECORDINGS = "session_based_days_7500_session_300_contribution_5_threshold_15_limit_50_skip_30_top_n_listeners_1000"
LIVE = re.compile(r"\blive\b|\d{4}\W\d{2}\W\d{2}", re.I)
LOOKUP_BATCH = 100
SEED_TRIES = 4
ENOUGH = 10


class NotFound(ServiceError):
    pass


def enabled() -> bool:
    return True


def _search(artist: str, title: str = "") -> list[dict]:
    return request_json(f"{LABS}/recording-search/json", {"query": f"{artist} {title}".strip()}) or []


def _lookup(mbids: list[str]) -> dict[str, dict]:
    """Recording details (names, length, canonical release, artist MBIDs) by recording MBID."""
    found = {}
    for i in range(0, len(mbids), LOOKUP_BATCH):
        rows = request_json(f"{LABS}/recording-mbid-lookup/json", method="POST",
                            body=[{"recording_mbid": m} for m in mbids[i:i + LOOKUP_BATCH]]) or []
        found.update({r["recording_mbid"]: r for r in rows})
    return found


def _candidates(artist: str, title: str) -> list[dict]:
    """Search results that are the song, studio recordings first."""
    rows = [r for r in _search(artist, title) if same_song(artist, title, r["artist_credit_name"], r["recording_name"])]
    if not rows:
        raise NotFound(f'ListenBrainz doesn\'t know "{title}" by {artist}')
    return sorted(rows, key=lambda r: bool(LIVE.search(r.get("release_name") or "")))


def _recording(artist: str, title: str) -> dict:
    """The studio recording of the song, with its details."""
    best = _candidates(artist, title)[0]
    return _lookup([best["recording_mbid"]]).get(best["recording_mbid"], best)


def _artist_mbid(artist: str) -> str:
    rows = [r for r in _search(artist) if same_artist(artist, r["artist_credit_name"])]
    if not rows:
        raise NotFound(f'ListenBrainz doesn\'t know the artist "{artist}"')
    mbids = _lookup([rows[0]["recording_mbid"]]).get(rows[0]["recording_mbid"], {}).get("artist_credit_mbids") or []
    if not mbids:
        raise NotFound(f'ListenBrainz doesn\'t know the artist "{artist}"')
    return mbids[0]


def _cover(row: dict) -> str:
    if row.get("caa_id") and row.get("caa_release_mbid"):
        return f"https://coverartarchive.org/release/{row['caa_release_mbid']}/{row['caa_id']}-250.jpg"
    return ""


def _track(row: dict, match: float) -> dict:
    return {
        "artist": row.get("artist_credit_name", ""),
        "title": row.get("recording_name", ""),
        "match": round(match, 3),
        "duration": (row.get("length") or 0) // 1000 or None,
        "url": f"https://listenbrainz.org/track/{row['recording_mbid']}",
        "image": _cover(row),
    }


def _with_details(rows: list[dict]) -> list[dict]:
    details = _lookup([r["recording_mbid"] for r in rows])
    return [{**details.get(r["recording_mbid"], {}), **r} for r in rows]


def similar_tracks(artist: str, title: str, limit: int = 40) -> list[dict]:
    """Songs played in the same sessions as the song (the recording of it with the most results)."""
    rows = []
    for seed in _candidates(artist, title)[:SEED_TRIES]:
        found = request_json(f"{LABS}/similar-recordings/json",
                             {"recording_mbids": seed["recording_mbid"], "algorithm": SIMILAR_RECORDINGS}) or []
        rows = max(rows, found, key=len)
        if len(rows) >= ENOUGH:
            break
    rows = _with_details(rows[:limit])
    top = max((r.get("score") or 0 for r in rows), default=0) or 1
    return [_track(r, (r.get("score") or 0) / top) for r in rows if r.get("recording_name")]


def similar_by_artist(artist: str, artists: int = 12, per_artist: int = 3) -> list[dict]:
    """Fallback for songs with no song-level similarity: popular songs of similar artists (LB Radio)."""
    mbid = _artist_mbid(artist)
    try:
        groups = request_json(RADIO + mbid, {"mode": "easy", "max_similar_artists": artists,
                                             "max_recordings_per_artist": per_artist, "pop_begin": 0, "pop_end": 100}) or {}
    except ValueError:  # LB Radio answers an empty body for artists it has nothing for
        groups = {}
    rows = [r for a, recs in groups.items() if a != mbid for r in recs]
    rows = [r for r in _with_details(rows) if r.get("recording_name")]
    return [_track(r, 1 - i / len(rows)) for i, r in enumerate(rows)]


def track_info(artist: str, title: str) -> dict:
    """Corrected artist/title and the canonical album of the song."""
    r = _recording(artist, title)
    return {
        "artist": r.get("artist_credit_name", artist),
        "title": r.get("recording_name", title),
        "album": r.get("release_name", ""),
        "duration": (r.get("length") or 0) // 1000 or None,
    }
