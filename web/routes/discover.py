import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

from flask import Blueprint, jsonify, render_template, request

from web.auth.guard import login_required
from web.converter.youtube import ConversionError
from web.discover import daily, deezer, lidarr, listenbrainz, navidrome, song
from web.discover.http import ServiceError
from web.discover.text import normalize
from web.library.store import LibraryError
from web.playlists import store as playlists

discover_bp = Blueprint("discover", __name__)

LOOKUP_THREADS = 8
UPSTREAM_ERROR = 424  # not 502: Cloudflare replaces 502 replies with its own page
FEW_SIMILAR = 10


def _similar_songs(artist: str, title: str, limit: int) -> list[dict]:
    """ListenBrainz's similar songs, or none when there is no title or ListenBrainz doesn't know the song."""
    if not title:
        return []
    try:
        return listenbrainz.similar_tracks(artist, title, limit)
    except listenbrainz.NotFound:
        return []


def _deezer_similar(artist: str, limit: int) -> list[dict]:
    """Deezer's songs for fans of the artist, or none when Deezer is unreachable."""
    try:
        return deezer.similar_tracks(artist, limit)
    except ServiceError:
        return []


def _album(artist: str, title: str) -> str:
    """The song's album, or "" when ListenBrainz can't tell."""
    try:
        return listenbrainz.track_info(artist, title)["album"]
    except ServiceError:
        return ""


def _body() -> dict:
    return request.get_json(silent=True) or {}


def _fields(source: dict, *names) -> list[str]:
    return [(source.get(n) or "").strip() for n in names]


def _unavailable(name: str):
    return jsonify(error=f"{name} is not configured"), 404


def _mark_owned(tracks: list[dict]) -> list[dict]:
    def owned(t):
        try:
            return navidrome.has_song(t["artist"], t["title"])
        except ServiceError:
            return None
    with ThreadPoolExecutor(LOOKUP_THREADS) as pool:
        for t, has in zip(tracks, pool.map(owned, tracks)):
            t["in_library"] = has
    return tracks


def _dedupe(tracks: list[dict], seed_artist: str, seed_title: str) -> list[dict]:
    seen, unique = {(normalize(seed_artist), normalize(seed_title))}, []
    for t in tracks:
        key = (normalize(t["artist"]), normalize(t["title"]))
        if key not in seen:
            seen.add(key)
            unique.append(t)
    return unique


@discover_bp.get("/discover")
@login_required
def page():
    return render_template("discover.html", daily=daily.enabled(), lidarr=lidarr.enabled(),
                           now_playing=navidrome.enabled(), songs=song.enabled(),
                           playlists=playlists.enabled())


@discover_bp.get("/api/discover/now-playing")
@login_required
def now_playing():
    if not navidrome.enabled():
        return _unavailable("Navidrome")
    try:
        return jsonify(playing=navidrome.now_playing())
    except ServiceError as e:
        return jsonify(error=str(e)), UPSTREAM_ERROR


@discover_bp.get("/api/discover/similar")
@login_required
def similar():
    if not listenbrainz.enabled():
        return _unavailable("ListenBrainz")
    artist, title = _fields(request.args, "artist", "title")
    if not artist:
        return jsonify(error="Enter an artist"), 400
    limit = max(5, min(request.args.get("limit", 40, type=int), 100))
    try:
        tracks = _similar_songs(artist, title, limit)
        source = "similar songs"
        if len(tracks) < FEW_SIMILAR:
            tracks += _deezer_similar(artist, limit)
            source = "similar songs and Deezer's artist radio" if tracks else source
        if not tracks:
            tracks, source = listenbrainz.similar_by_artist(artist), "top songs of similar artists"
    except listenbrainz.NotFound as e:
        return jsonify(error=str(e)), 404
    except ServiceError as e:
        return jsonify(error=str(e)), UPSTREAM_ERROR
    tracks = _dedupe(tracks, artist, title)[:limit]
    if navidrome.enabled():
        _mark_owned(tracks)
    return jsonify(source=source, tracks=tracks)


@discover_bp.post("/api/discover/covers")
@login_required
def covers():
    tracks = _body().get("tracks")
    if not isinstance(tracks, list):
        return jsonify(error="tracks must be a list"), 400
    return jsonify(images=deezer.covers([t for t in tracks if isinstance(t, dict)]))


@discover_bp.post("/api/discover/song")
@login_required
def get_song():
    if not song.enabled():
        return _unavailable("Saving discovered songs")
    artist, title, album = _fields(_body(), "artist", "title", "album")
    if not (artist and title):
        return jsonify(error="Artist and title are required"), 400
    try:
        if not album:
            album = _album(artist, title)
        result = song.fetch(artist, title, album, _body().get("duration"))
    except (ConversionError, LibraryError, ServiceError, subprocess.CalledProcessError) as e:
        return jsonify(error=str(e)), 400
    if navidrome.enabled():
        try:
            navidrome.start_scan()
        except ServiceError:
            pass
    return jsonify({**result, "file": os.path.join(song.DISCOVER_DIR, result["saved"])})


@discover_bp.post("/api/discover/album")
@login_required
def get_album():
    if not (lidarr.enabled() and listenbrainz.enabled()):
        return _unavailable("Lidarr")
    artist, title, album = _fields(_body(), "artist", "title", "album")
    try:
        if not album:
            album = _album(artist, title)
        if not album:
            return jsonify(error="ListenBrainz doesn't know which album this song is on"), 404
        return jsonify(lidarr.request_album(artist, album))
    except ServiceError as e:
        return jsonify(error=str(e)), 400


@discover_bp.get("/api/discover/daily")
@login_required
def daily_tracks():
    if not daily.enabled():
        return _unavailable("Daily Discover")
    return jsonify(tracks=daily.tracks())


@discover_bp.post("/api/discover/daily/keep")
@login_required
def keep_daily():
    if not daily.enabled():
        return _unavailable("Daily Discover")
    try:
        kept = daily.keep(_body().get("entry") or "")
        return jsonify(kept=kept.name, file=str(kept))
    except (daily.DailyError, OSError) as e:
        return jsonify(error=str(e)), 400
