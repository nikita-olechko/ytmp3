from flask import Blueprint, jsonify, request

from web.auth.guard import login_required
from web.discover import navidrome
from web.discover.http import ServiceError
from web.playlists import store

playlists_bp = Blueprint("playlists", __name__)


def _unavailable():
    return jsonify(error="Playlists are not configured"), 404


@playlists_bp.get("/api/playlists")
@login_required
def list_playlists():
    if not store.enabled():
        return _unavailable()
    return jsonify(playlists=store.names())


@playlists_bp.post("/api/playlists")
@login_required
def create_playlist():
    if not store.enabled():
        return _unavailable()
    try:
        name = store.create((request.get_json(silent=True) or {}).get("name", ""))
    except store.PlaylistError as e:
        return jsonify(error=str(e)), 400
    return jsonify(name=name, playlists=store.names())


def _library_file(body: dict) -> str | None:
    if body.get("file"):
        return body["file"]
    artist, title = (body.get("artist") or "").strip(), (body.get("title") or "").strip()
    if not (artist and title and navidrome.enabled()):
        return None
    return navidrome.song_file(artist, title)


@playlists_bp.post("/api/playlists/add")
@login_required
def add_song():
    if not store.enabled():
        return _unavailable()
    body = request.get_json(silent=True) or {}
    names = [n for n in body.get("playlists") or [] if isinstance(n, str)]
    if not names:
        return jsonify(error="Pick a playlist"), 400
    try:
        song = _library_file(body)
        if not song:
            return jsonify(error="Not found in the library"), 404
        added = [n for n in names if store.add(n, song)]
    except store.PlaylistError as e:
        return jsonify(error=str(e)), 400
    except ServiceError as e:
        return jsonify(error=str(e)), 424
    if added and navidrome.enabled():
        try:
            navidrome.start_scan()
        except ServiceError:
            pass
    return jsonify(added=added, already=[n for n in names if n not in added])
