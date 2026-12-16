"use strict";
// GhostPlaylist — interfaz. Todo el texto que viene de la API se pinta con textContent.
const TOKEN = document.querySelector('meta[name="gp-token"]').content;
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const api = async (path, opts = {}) => {
  const r = await fetch(path, {...opts, headers: {"X-Token": TOKEN, "Content-Type": "application/json", ...(opts.headers || {})}});
  const j = await r.json().catch(() => ({error: "Respuesta no válida"}));
  if (!r.ok) throw new Error(j.error || ("HTTP " + r.status));
  return j;
};
const el = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const k of kids) if (k) e.append(k);
  return e;
};
const mmss = s => `${Math.floor((s || 0) / 60)}:${String((s || 0) % 60).padStart(2, "0")}`;
const hm = s => { const m = Math.round(s / 60); return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min` : `${m} min`; };
const toast = (msg, ms = 2600) => { const t = el("div", {class: "toast", text: msg}); document.body.append(t); setTimeout(() => t.remove(), ms); };

// ---------- pestañas
$$(".tabs button").forEach(b => b.onclick = () => {
  $$(".tabs button").forEach(x => x.classList.toggle("on", x === b));
  $$(".tab").forEach(t => t.classList.toggle("on", t.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "historial") loadHistory();
});

// ---------- semillas con autocompletado
const seedsBox = $("#seeds");
function addSeed(value = "") {
  if ($$(".seed", seedsBox).length >= 10) return;
  const input = el("input", {placeholder: "Artista - Canción  o enlace", "aria-label": "Canción semilla"});
  const row = el("div", {class: "seed"}, el("span", {class: "num"}), input,
    el("button", {type: "button", class: "x", title: "Quitar", text: "×", onclick: () => { row.remove(); renumber(); }}));
  input.value = value;
  let timer = null, items = [], act = -1, drop = null;
  const close = () => { if (drop) drop.remove(); drop = null; act = -1; };
  const choose = t => {
    input.value = `${t.artist} - ${t.title}`;
    row.dataset.link = t.link || "";
    row.classList.add("ok");
    $("img.mini", row)?.remove();
    if (t.cover) row.insertBefore(el("img", {class: "mini", src: t.cover, alt: ""}), input);
    close();
  };
  input.addEventListener("input", () => {
    row.dataset.link = ""; row.classList.remove("ok"); $("img.mini", row)?.remove();
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 3 || /^https?:/i.test(q)) { close(); return; }
    timer = setTimeout(async () => {
      try { items = await api("/api/buscar?n=8&q=" + encodeURIComponent(q)); } catch (e) { items = []; }
      if (input.value.trim() !== q) return;
      close();
      if (!items.length) return;
      drop = el("div", {class: "drop", role: "listbox"});
      items.forEach((t, i) => drop.append(el("button", {type: "button", role: "option", onmousedown: ev => { ev.preventDefault(); choose(t); }},
        t.cover ? el("img", {src: t.cover, alt: ""}) : null,
        el("div", {class: "t"}, el("b", {text: t.title + (t.explicit ? "  [E]" : "")}), el("span", {text: `${t.artist} · ${t.album} · ${mmss(t.duration)}`})))));
      row.append(drop);
    }, 320);
  });
  input.addEventListener("keydown", e => {
    if (!drop) return;
    const bs = $$("button", drop);
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); act = (act + (e.key === "ArrowDown" ? 1 : -1) + bs.length) % bs.length;
      bs.forEach((b, i) => b.classList.toggle("act", i === act));
    } else if (e.key === "Enter" && act >= 0) { e.preventDefault(); choose(items[act]); }
    else if (e.key === "Escape") close();
  });
  input.addEventListener("blur", () => setTimeout(close, 150));
  seedsBox.append(row); renumber();
  return input;
}
function renumber() { $$(".seed", seedsBox).forEach((r, i) => $(".num", r).textContent = String(i + 1).padStart(2, "0")); }
for (let i = 0; i < 5; i++) addSeed();
$("#add-seed").onclick = () => addSeed().focus();

// ---------- perfiles y lectura del encargo
let PROFILES = [];
api("/api/perfiles").then(ps => {
  PROFILES = ps;
  ps.forEach(p => $("#profile").append(el("option", {value: p.key, text: `${p.name} — ${p.description}`})));
}).catch(() => {});
const F = $("#f");
let briefTimer = null;
const showBrief = async () => {
  const txt = F.brief.value.trim(), chips = $("#chips");
  chips.textContent = "";
  if (!txt && F.profile.value === "auto") return;
  try {
    const b = await api(`/api/entender?texto=${encodeURIComponent(txt)}&perfil=${F.profile.value}`);
    b.profile.notes.forEach((n, i) => chips.append(el("span", {class: "chip" + (i ? "" : " k"), text: n})));
    if (b.count) chips.append(el("span", {class: "chip", text: b.count + " canciones"}));
    if (b.minutes) chips.append(el("span", {class: "chip", text: hm(b.minutes * 60)}));
  } catch (e) {}
};
F.brief.addEventListener("input", () => { clearTimeout(briefTimer); briefTimer = setTimeout(showBrief, 350); });
F.profile.addEventListener("change", showBrief);
F.mode.addEventListener("change", () => {
  const m = F.mode.value === "minutes";
  $("#qty-label").textContent = m ? "Minutos" : "Canciones";
  F.qty.value = m ? 120 : 30;
});
$("#pop-auto").addEventListener("change", e => { F.popularity.disabled = e.target.checked; $("#pop-out").textContent = e.target.checked ? "auto" : F.popularity.value; });
F.popularity.addEventListener("input", () => $("#pop-out").textContent = F.popularity.value);

// ---------- generar
let lastReq = null, current = null;
function buildReq() {
  const seeds = $$(".seed", seedsBox).map(r => r.dataset.link || $("input", r).value.trim()).filter(Boolean);
  const qty = parseInt(F.qty.value, 10) || null;
  const req = {
    seeds, brief: F.brief.value.trim(), client: F.client.value.trim(), title: F.title.value.trim(),
    profile: F.profile.value, flow: F.flow.value || null, include_seeds: F.include_seeds.checked,
    max_per_artist: F.max_per_artist.value || null,
    exclude_artists: F.exclude.value.split(",").map(s => s.trim()).filter(Boolean),
    explicit: F.explicit.value === "" ? null : F.explicit.value === "si",
    popularity: $("#pop-auto").checked ? null : (parseInt(F.popularity.value, 10) / 100),
  };
  if (F.mode.value === "minutes") req.minutes = qty; else req.count = qty;
  return req;
}
async function run(req) {
  const go = $("#go"), log = $("#log");
  go.disabled = true; go.textContent = "GENERANDO...";
  $("#term").classList.remove("hidden"); log.textContent = "";
  let n = 0;
  try {
    const {id} = await api("/api/crear", {method: "POST", body: JSON.stringify(req)});
    for (;;) {
      await new Promise(r => setTimeout(r, 700));
      const j = await api(`/api/trabajo?id=${id}&desde=${n}`);
      j.log.forEach(l => log.textContent += "> " + l + "\n"); n = j.n; log.scrollTop = log.scrollHeight;
      if (j.state === "ok") { render(j.result); break; }
      if (j.state === "error") { log.textContent += "ERROR: " + j.error + "\n"; toast(j.error, 5000); break; }
    }
  } catch (e) { log.textContent += "ERROR: " + e.message + "\n"; toast(e.message, 5000); }
  go.disabled = false; go.textContent = "GENERAR PLAYLIST";
}
F.addEventListener("submit", e => {
  e.preventDefault();
  const req = buildReq();
  if (!req.seeds.length) { toast("Pon al menos una canción semilla."); return; }
  lastReq = req; run(req);
});
$("#regen").onclick = () => { if (lastReq) run({...lastReq, random_seed: Math.floor(Math.random() * 1e6)}); };

// ---------- resultado
const player = $("#player"); let playing = null;
function playBtn(t) {
  const b = el("button", {class: "play", type: "button", title: "Escuchar 30 s", text: "▶"});
  if (!t.preview) { b.disabled = true; return b; }
  b.onclick = () => {
    if (playing === b) { player.pause(); b.classList.remove("on"); b.textContent = "▶"; playing = null; return; }
    if (playing) { playing.classList.remove("on"); playing.textContent = "▶"; }
    player.src = t.preview; player.play().catch(() => {}); b.classList.add("on"); b.textContent = "■"; playing = b;
  };
  return b;
}
player.onended = () => { if (playing) { playing.classList.remove("on"); playing.textContent = "▶"; playing = null; } };

function render(pl) {
  current = pl;
  $("#empty").classList.add("hidden"); $("#result").classList.remove("hidden");
  $("#open-folder").classList.add("hidden");
  $("#r-title").textContent = pl.title;
  drawList();
  const w = $("#r-warn");
  w.textContent = (pl.warnings || []).join("  ·  ");
  w.classList.toggle("hidden", !(pl.warnings || []).length);
}
function drawList() {
  const pl = current, ol = $("#list");
  ol.textContent = "";
  const dur = pl.tracks.reduce((a, t) => a + (t.duration || 0), 0);
  const arts = new Set(pl.tracks.map(t => t.artist_id)).size;
  $("#r-sub").textContent = `${pl.profile.name} · ${pl.tracks.length} canciones · ${hm(dur)} · ${arts} artistas · ${(pl.alternates || []).length} de reserva`;
  pl.tracks.forEach((t, i) => {
    const meta = [t.bpm_used ? t.bpm_used + " BPM" : "", t.release ? t.release.slice(0, 4) : "", mmss(t.duration)].filter(Boolean).join(" · ");
    const ops = el("div", {class: "ops"},
      el("button", {type: "button", title: "Subir", text: "↑", onclick: () => move(i, -1)}),
      el("button", {type: "button", title: "Bajar", text: "↓", onclick: () => move(i, 1)}),
      el("button", {type: "button", title: "Cambiar por otra parecida", text: "⇄", onclick: () => swap(i)}),
      el("button", {type: "button", title: "Quitar", text: "×", onclick: () => remove(i)}),
      el("a", {href: t.link, target: "_blank", rel: "noopener", title: "Abrir en Deezer"}, el("button", {type: "button", text: "↗"})));
    const title = el("b", {text: t.title}); if (t.explicit) title.append(el("span", {class: "e", text: "E"}));
    ol.append(el("li", {class: t.is_seed ? "seedrow" : ""},
      playBtn(t), el("span", {class: "n", text: String(i + 1)}),
      t.cover ? el("img", {src: t.cover, alt: "", loading: "lazy"}) : el("span", {class: "nc"}),
      el("div", {class: "tt"}, title, el("span", {text: t.artist}), el("span", {class: "why", text: t.reason || ""})),
      el("span", {class: "meta", text: meta}), ops));
  });
}
function move(i, d) { const a = current.tracks, j = i + d; if (j < 0 || j >= a.length) return; [a[i], a[j]] = [a[j], a[i]]; drawList(); }
function remove(i) { current.tracks.splice(i, 1); drawList(); }
function swap(i) {
  const alt = current.alternates || [];
  if (!alt.length) { toast("No quedan canciones de reserva. Prueba ↻ OTRA VERSIÓN."); return; }
  const used = new Set(current.tracks.map(t => t.artist_id));
  let k = alt.findIndex(t => !used.has(t.artist_id)); if (k < 0) k = 0;
  const [n] = alt.splice(k, 1); alt.push(current.tracks[i]); current.tracks[i] = n; drawList();
}
$("#copy").onclick = async () => {
  const txt = current.tracks.map(t => `${t.artist} - ${t.title}`).join("\n");
  try { await navigator.clipboard.writeText(txt); toast("Lista copiada (" + current.tracks.length + " canciones)"); }
  catch (e) { toast("No se pudo copiar"); }
};
let lastFolder = null;
$("#export").onclick = async () => {
  const formatos = $$(".export input:checked").map(c => c.value);
  if (!formatos.length) return toast("Elige al menos un formato");
  try {
    const r = await api("/api/exportar", {method: "POST", body: JSON.stringify({playlist: current, formatos})});
    lastFolder = r.folder; $("#open-folder").classList.remove("hidden");
    toast("Guardado: " + r.files.length + " archivos", 3500);
  } catch (e) { toast(e.message, 5000); }
};
$("#open-folder").onclick = () => api("/api/abrir-carpeta", {method: "POST", body: JSON.stringify({folder: lastFolder})}).catch(e => toast(e.message));

// ---------- historial
async function loadHistory() {
  const ul = $("#hist"); ul.textContent = "";
  let hs = [];
  try { hs = await api("/api/historial"); } catch (e) { ul.append(el("li", {text: e.message})); return; }
  if (!hs.length) ul.append(el("li", {class: "mut", text: "Todavía no has creado ninguna playlist."}));
  hs.forEach(h => ul.append(el("li", {onclick: async () => {
    try { render(await api("/api/historial/ver?id=" + encodeURIComponent(h.id))); $('[data-tab="crear"]').click(); } catch (e) { toast(e.message); }
  }}, el("span", {class: "d", text: h.created || ""}), el("span", {class: "c", text: h.client || "—"}),
    el("span", {text: h.title || ""}), el("span", {class: "mut", text: `${h.tracks} canciones · ${h.profile || ""}`}))));
}

// ---------- ajustes
async function loadSettings() {
  try {
    const s = await api("/api/ajustes");
    const p = $("#st-lastfm"); p.textContent = "LAST.FM: " + (s.lastfm ? "ON" : "OFF"); p.className = "pill " + (s.lastfm ? "ok" : "off");
  } catch (e) {}
}
$("#lf-save").onclick = async () => {
  const msg = $("#lf-msg"); msg.textContent = "Probando...";
  try {
    const r = await api("/api/ajustes", {method: "POST", body: JSON.stringify({lastfm_api_key: $("#lf-key").value.trim()})});
    msg.textContent = !r.lastfm ? "Clave quitada." : (r.ok ? "Funciona. Las próximas playlists usarán Last.fm." : "Guardada, pero Last.fm no la acepta. Revisa que sea la API key.");
    $("#lf-key").value = ""; loadSettings();
  } catch (e) { msg.textContent = e.message; }
};
loadSettings();
