const features = window.discoverFeatures;
const seedForm = document.getElementById("seed");
const artistInput = document.getElementById("seed-artist");
const titleInput = document.getElementById("seed-title");
const seedStatus = document.getElementById("seed-status");
const similarList = document.getElementById("similar");
const hideOwned = document.getElementById("hide-owned");
const playingButton = document.getElementById("playing");

function withPlaylists(message, added) {
  return added ? `${message} · ${added}` : message;
}

function actionButton(label, run, className = "") {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  if (className) button.className = className;
  button.addEventListener("click", async () => {
    const row = button.closest("li");
    const status = row.querySelector(".status");
    row.querySelectorAll("button").forEach((b) => (b.disabled = true));
    status.textContent = `${label}…`;
    status.className = "status";
    try {
      status.textContent = await run();
      status.classList.add("ok");
    } catch (e) {
      status.textContent = e.message;
      status.classList.add("bad");
      row.querySelectorAll("button").forEach((b) => (b.disabled = false));
    }
  });
  return button;
}

function trackRow(title, sub, image, buttons, keepImage = false) {
  const li = document.createElement("li");
  li.innerHTML = `<img alt="" loading="lazy"><div class="info"><span class="title"></span><span class="sub"></span><span class="status"></span></div><div class="actions"></div>`;
  li.querySelector(".title").textContent = title;
  li.querySelector(".sub").textContent = sub;
  const img = li.querySelector("img");
  if (image) img.src = image;
  else if (!keepImage) img.remove();
  li.querySelector(".actions").append(...buttons);
  return li;
}

function moreLikeThis(artist, title) {
  const more = document.createElement("button");
  more.type = "button";
  more.className = "link";
  more.textContent = "More like this";
  more.addEventListener("click", () => {
    artistInput.value = artist;
    titleInput.value = title;
    findSimilar();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
  return more;
}

function similarRow(t) {
  const buttons = [];
  if (features.songs) {
    buttons.push(actionButton("Get song", async () => {
      playlistPicker.require();
      const r = await api("/api/discover/song", { artist: t.artist, title: t.title, duration: t.duration });
      return withPlaylists(`Saved ${r.saved}`, await playlistPicker.add({ file: r.file }));
    }));
  }
  if (t.in_library) {
    buttons.push(actionButton("Add to playlist", () => playlistPicker.add({ artist: t.artist, title: t.title }), "add-only"));
  }
  if (features.lidarr) {
    buttons.push(actionButton("Get album", async () => {
      const r = await api("/api/discover/album", { artist: t.artist, title: t.title });
      return `${r.album}: ${r.status}`;
    }));
  }
  buttons.push(moreLikeThis(t.artist, t.title));
  const owned = t.in_library ? " · in library" : "";
  const li = trackRow(t.title, `${t.artist} · ${Math.round(t.match * 100)}% match${owned}`, t.image, buttons, true);
  li.dataset.owned = t.in_library ? "1" : "";
  return li;
}

function applyFilter() {
  similarList.querySelectorAll("li").forEach((li) => (li.hidden = hideOwned.checked && li.dataset.owned === "1"));
}

async function fillCovers(tracks, rows) {
  const missing = tracks.map((t, i) => [t, rows[i]]).filter(([t]) => !t.image);
  if (!missing.length) return;
  try {
    const { images } = await api("/api/discover/covers", { tracks: missing.map(([t]) => ({ artist: t.artist, title: t.title })) });
    missing.forEach(([, row], i) => {
      if (images[i]) row.querySelector("img").src = images[i];
    });
  } catch {
    // Covers are decoration; the list works without them.
  }
}

async function findSimilar() {
  const artist = artistInput.value.trim();
  if (!artist) return;
  seedStatus.textContent = "Looking up similar songs…";
  similarList.replaceChildren();
  try {
    const params = new URLSearchParams({ artist, title: titleInput.value.trim() });
    const data = await api(`/api/discover/similar?${params}`);
    const owned = data.tracks.filter((t) => t.in_library).length;
    seedStatus.textContent = `${data.tracks.length} ${data.source}, ${owned} already in the library`;
    const rows = data.tracks.map(similarRow);
    similarList.replaceChildren(...rows);
    applyFilter();
    fillCovers(data.tracks, rows);
  } catch (e) {
    seedStatus.textContent = e.message;
  }
}

seedForm.addEventListener("submit", (e) => {
  e.preventDefault();
  findSimilar();
});
hideOwned.addEventListener("change", applyFilter);

if (playingButton) {
  playingButton.addEventListener("click", async () => {
    seedStatus.textContent = "Checking Navidrome…";
    try {
      const { playing } = await api("/api/discover/now-playing");
      if (!playing.length) {
        seedStatus.textContent = "Nothing is playing right now";
        return;
      }
      const latest = playing.reduce((a, b) => (b.minutes_ago < a.minutes_ago ? b : a));
      artistInput.value = latest.artist;
      titleInput.value = latest.title;
      findSimilar();
    } catch (e) {
      seedStatus.textContent = e.message;
    }
  });
}

const dailyList = document.getElementById("daily-list");
const dailyStatus = document.getElementById("daily-status");

async function loadDaily() {
  try {
    const { tracks } = await api("/api/discover/daily");
    dailyStatus.textContent = tracks.length ? `${tracks.length} songs` : "Nothing today yet";
    dailyList.replaceChildren(...tracks.map((t) => {
      const buttons = [actionButton("Keep", async () => {
        playlistPicker.require();
        const r = await api("/api/discover/daily/keep", { entry: t.entry });
        return withPlaylists(`Kept as ${r.kept}`, await playlistPicker.add({ file: r.file }));
      })];
      if (t.artist) buttons.push(moreLikeThis(t.artist, t.title));
      return trackRow(t.title, t.artist, "", buttons);
    }));
  } catch (e) {
    dailyStatus.textContent = e.message;
  }
}

if (dailyList) loadDaily();

const params = new URLSearchParams(location.search);
if (params.get("artist")) {
  artistInput.value = params.get("artist");
  titleInput.value = params.get("title") || "";
  findSimilar();
}
