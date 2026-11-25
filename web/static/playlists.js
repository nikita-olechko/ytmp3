// "Add to playlist" switch: while on, saved, kept and owned songs are added to the chosen playlists.
const playlistPicker = (() => {
  const toggle = document.getElementById("pl-on");
  if (!toggle) return { active: () => false, require: () => {}, add: async () => "" };
  const picker = document.getElementById("pl-picker");
  const list = document.getElementById("pl-list");
  const nameInput = document.getElementById("pl-name");
  const createButton = document.getElementById("pl-create");
  const summary = document.getElementById("pl-summary");
  let names = [];

  const load = (key, fallback) => {
    try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
  };
  const save = (key, value) => {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage unavailable */ }
  };
  let chosen = new Set(load("playlists.chosen", []));

  const selected = () => names.filter((n) => chosen.has(n));

  function showSummary(message) {
    const picked = selected();
    summary.className = "hint";
    if (message) summary.textContent = message;
    else if (!toggle.checked) summary.textContent = "";
    else if (picked.length) summary.textContent = `→ ${picked.join(", ")}`;
    else {
      summary.textContent = "Pick one or more playlists";
      summary.classList.add("bad");
    }
  }

  function chip(name) {
    const label = document.createElement("label");
    label.className = "chip";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = chosen.has(name);
    box.addEventListener("change", () => {
      box.checked ? chosen.add(name) : chosen.delete(name);
      save("playlists.chosen", [...chosen]);
      showSummary();
    });
    label.append(box, document.createTextNode(name));
    label.dataset.name = name.toLowerCase();
    return label;
  }

  function filter() {
    const typed = nameInput.value.trim();
    const query = typed.toLowerCase();
    list.querySelectorAll(".chip").forEach((c) => (c.hidden = !c.dataset.name.includes(query)));
    createButton.disabled = !typed || names.some((n) => n.toLowerCase() === query);
  }

  function render(newNames) {
    names = newNames;
    list.replaceChildren(...names.map(chip));
    filter();
    showSummary();
  }

  async function refresh() {
    try {
      render((await api("/api/playlists")).playlists);
    } catch (e) {
      showSummary(e.message);
    }
  }

  async function create() {
    const name = nameInput.value.trim();
    if (!name || createButton.disabled) return;
    createButton.disabled = true;
    try {
      const r = await api("/api/playlists", { name });
      chosen.add(r.name);
      save("playlists.chosen", [...chosen]);
      nameInput.value = "";
      render(r.playlists);
    } catch (e) {
      showSummary(e.message);
      summary.classList.add("bad");
      filter();
    }
  }

  function setActive(on) {
    toggle.checked = on;
    picker.hidden = !on;
    document.body.classList.toggle("adding", on);
    save("playlists.on", on);
    if (on && !names.length) refresh();
    showSummary();
  }

  toggle.addEventListener("change", () => setActive(toggle.checked));
  nameInput.addEventListener("input", filter);
  nameInput.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    create();
  });
  createButton.addEventListener("click", create);
  setActive(load("playlists.on", false));

  function require() {
    if (toggle.checked && !selected().length) throw new Error("Pick a playlist first, or turn off Add to playlist");
  }

  async function add(song) {
    if (!toggle.checked) return "";
    require();
    const r = await api("/api/playlists/add", { ...song, playlists: selected() });
    const parts = [];
    if (r.added.length) parts.push(`added to ${r.added.join(", ")}`);
    if (r.already.length) parts.push(`already in ${r.already.join(", ")}`);
    return parts.join("; ");
  }

  return { active: () => toggle.checked, require, add };
})();
