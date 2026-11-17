"use strict";
/* Liberté — interfaz. Sin dependencias. Todo dato dinámico se inserta como texto, nunca como HTML. */

const app = document.getElementById("app");
let timer = null;

// ---------- utilidades ----------
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid == null || kid === false) continue;
    el.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
function put(el, ...kids) { el.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false)); }
function show(...nodes) { put(app, ...nodes); }

// Iconos: trazos constantes definidos aquí (no contienen datos del usuario).
const ICONS = {
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>',
  download: '<path d="M12 4v12M7 11l5 5 5-5M5 20h14"/>',
  play: '<path d="M8 5.5v13l11-6.5z" fill="currentColor"/>',
  pause: '<path d="M8 5v14M16 5v14"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.4v.1"/>',
  question: '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.7.4-1.1.9-1.1 1.8M12 16.6v.1"/>',
  music: '<path d="M9 18V6l10-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="16" r="2.5"/>',
  external: '<path d="M14 5h5v5M19 5l-8 8M11 7H6v11h11v-5"/>',
  trash: '<path d="M5 7h14M9 7V5h6v2M7 7l1 12h8l1-12"/>',
  shield: '<path d="M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2" fill="currentColor"/>',
  user: '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c1-4 4-5.5 7-5.5s6 1.5 7 5.5"/>',
  refresh: '<path d="M19 12a7 7 0 1 1-2.1-5M19 4v4h-4"/>',
  headphones: '<path d="M5 14v-2a7 7 0 0 1 14 0v2"/><path d="M5 14h3v5H6a1 1 0 0 1-1-1zM19 14h-3v5h2a1 1 0 0 0 1-1z"/>',
  sliders: '<path d="M5 7h8M5 17h1M11 17h8"/><circle cx="16" cy="7" r="2.2"/><circle cx="8.5" cy="17" r="2.2"/>',
  undo: '<path d="M9 6L4 11l5 5M4 11h10a5 5 0 0 1 0 10h-3"/>',
  skip: '<path d="M6 5l9 7-9 7zM18 5v14"/>',
};
function icon(name, size = 18) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size); svg.setAttribute("height", size);
  svg.setAttribute("fill", "none"); svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2"); svg.setAttribute("stroke-linecap", "round"); svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true"); svg.setAttribute("class", "ico");
  svg.innerHTML = ICONS[name] || "";
  return svg;
}

async function api(path, opts = {}) {
  const init = { method: opts.method || (opts.body ? "POST" : "GET"), headers: {} };
  if (opts.body) { init.headers["content-type"] = "application/json"; init.body = JSON.stringify(opts.body); }
  let res;
  try { res = await fetch(path, init); }
  catch { throw new Error("No hay conexión con Liberté. ¿Sigue abierta la aplicación?"); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Algo ha fallado. Inténtalo de nuevo.");
  return data;
}

function toast(msg, isError) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = "show" + (isError ? " err" : "");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (t.className = ""), isError ? 6000 : 3000);
}
const guard = (fn) => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, true); } };

/** Diálogo de confirmación propio. Devuelve true si se acepta. */
function confirmDialog({ title, body, confirm = "Confirmar", cancel = "Cancelar", danger = false }) {
  return new Promise((resolve) => {
    const dlg = h("dialog", { class: "modal", "aria-labelledby": "dlg-title" });
    const close = (v) => { dlg.close(); dlg.remove(); resolve(v); };
    put(dlg, h("div", { class: "stack" },
      h("h3", { id: "dlg-title", style: "font-size:1.25rem" }, title),
      typeof body === "string" ? h("p", { class: "sub" }, body) : body,
      h("div", { class: "row end", style: "margin-top:8px" },
        h("button", { class: "btn ghost small", onclick: () => close(false) }, cancel),
        h("button", { class: "btn small" + (danger ? " danger" : ""), onclick: () => close(true), autofocus: true }, confirm))));
    dlg.addEventListener("cancel", (e) => { e.preventDefault(); close(false); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

function mmss(s) {
  if (s == null || s === "") return "–";
  s = Math.round(s);
  return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
}
function human(seconds) {
  if (!isFinite(seconds) || seconds <= 0) return "";
  if (seconds < 60) return "menos de un minuto";
  const m = Math.round(seconds / 60);
  return m === 1 ? "1 minuto" : `${m} minutos`;
}
const nf = new Intl.NumberFormat("es");
function poll(fn, ms) { stopPoll(); timer = setInterval(fn, ms); }
function stopPoll() { if (timer) clearInterval(timer); timer = null; }
function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }

const CONF = { high: "Exacta", medium: "Probable", low: "Dudosa", none: "No encontrada" };
const CONF_ICON = { high: "check", medium: "check", low: "question", none: "x", error: "alert" };
const VERSION = {
  live: "en vivo", karaoke: "un karaoke", instrumental: "instrumental", cover: "un cover o tributo", acoustic: "versión acústica",
  demo: "una demo", remix: "un remix", mix: "otra mezcla", mashup: "un mashup", speed: "acelerada o ralentizada",
  video: "un vídeo o lyric", version: "otra versión", edit: "otra edición", extended: "versión extendida",
  rerecorded: "una regrabación", orchestral: "versión orquestal", piano: "versión de piano", "8bit": "versión 8-bit o nana",
  session: "una sesión", commentary: "un comentario",
};
const cap = (x) => x.charAt(0).toUpperCase() + x.slice(1);
function reasonTag(code, cand) {
  const [k, v] = code.split(":");
  const d = cand && cand.dur_diff != null ? Math.round(cand.dur_diff) : null;
  const map = {
    isrc: ["good", "ISRC coincide"], album_same: ["good", "Mismo álbum"], album_similar: ["good", "Álbum similar"],
    album_diff: ["", "Otro álbum"], compilation: ["warn", "Recopilatorio"],
    artist_mismatch: ["bad", "Otro artista"], artist_alias: ["", "Artista con nombre abreviado"], title_mismatch: ["bad", "Otro título"],
    version_new: ["bad", ["version", "edit", "mix"].includes(v) ? cap(VERSION[v]) : "Es " + (VERSION[v] || v)],
    version_missing: ["warn", "No indica: " + (VERSION[v] || v)],
    duration_off: ["warn", "Duración distinta" + (d != null ? ` (${d} s)` : "")],
    not_album_audio: null, official_video: ["warn", "Vídeo oficial, no audio del álbum"], user_upload: ["warn", "Subido por un usuario"],
  };
  const m = map[k];
  return m ? h("span", { class: "tag " + m[0] }, m[1]) : null;
}
function cover(url, small) {
  const cls = "cover" + (small ? " sm" : "");
  return url ? h("img", { class: cls, src: url, alt: "", loading: "lazy", referrerpolicy: "no-referrer" })
             : h("div", { class: cls, "aria-hidden": "true" }, icon("music", small ? 18 : 22));
}
function metaLine(...parts) { return parts.filter(Boolean).join(" · "); }
function propBar(c, showRest) {
  const total = c.total || 1, seg = (cls, n) => n ? h("i", { class: cls, style: `flex:${n}` }) : null;
  const rest = showRest ? Math.max(0, c.total - c.searched) : 0;
  return h("div", { class: "prop", role: "img", "aria-label": `${c.high} exactas, ${c.medium} probables, ${c.low} dudosas, ${c.none} no encontradas de ${total}` },
    seg("high", c.high), seg("medium", c.medium), seg("low", c.low), seg("none", c.none), seg("rest", rest));
}
function legend(c) {
  return h("div", { class: "legend" },
    h("span", { class: "high" }, `${nf.format(c.high)} exactas`), h("span", { class: "medium" }, `${nf.format(c.medium)} probables`),
    h("span", { class: "low" }, `${nf.format(c.low)} dudosas`), h("span", { class: "none" }, `${nf.format(c.none)} no encontradas`));
}
function tiles(c) {
  const tile = (cls, n, label) => h("div", { class: "tile " + cls }, h("b", null, nf.format(n)), h("span", null, label));
  return h("div", { class: "tiles" }, tile("high", c.high, "Exactas"), tile("medium", c.medium, "Probables"),
    tile("low", c.low, "Dudosas"), tile("none", c.none, "No encontradas"));
}
function pageHead(title, sub) { return h("div", { class: "page-head" }, h("h2", null, title), sub ? h("p", { class: "sub" }, sub) : null); }

// ---------- rutas ----------
window.addEventListener("hashchange", route);
async function route() {
  stopPoll();
  const parts = location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts[0] === "transferencias") return;          // ancla dentro de la portada
  window.scrollTo(0, 0);
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("on", !parts.length));
  show(h("div", { class: "loading" }, h("div", { class: "spinner", role: "status", "aria-label": "Cargando" })));
  try {
    if (!parts.length) return await viewHome();
    if (parts[0] === "new") return viewNew();
    if (parts[0] === "t" && parts[1]) return await viewTransfer(Number(parts[1]), parts[2]);
    go("#/");
  } catch (e) {
    show(h("div", { class: "card empty" }, h("div", { class: "bubble danger" }, icon("alert", 28)), h("h3", null, "No se pudo abrir esta pantalla"),
      h("p", null, e.message), h("a", { class: "btn ghost", href: "#/" }, "Volver al inicio")));
  }
}

// ---------- portada ----------
async function viewHome() {
  const transfers = await api("/api/transfers");
  const feature = (ico, title, text) => h("div", { class: "card feature" }, h("div", { class: "bubble" }, icon(ico, 22)), h("h3", null, title), h("p", { class: "sub" }, text));
  const demoRow = (cls, art, t, a, right) => h("div", { class: "demo-row " + cls }, h("div", { class: "demo-art " + art }, icon("music", 20)),
    h("div", { class: "grow" }, h("div", { class: "t" }, t), h("div", { class: "a" }, a)), right);
  const how = (n, t, d) => h("div", { class: "howstep" }, h("div", { class: "n" }, `PASO ${n}`), h("h3", null, t), h("p", { class: "sub" }, d));
  const mine = h("div", { class: "section-head" }, h("h2", null, "Tus transferencias"),
    transfers.length ? h("a", { class: "btn ghost small", href: "#/new" }, "Nueva") : null);
  show(
    h("section", { class: "hero" },
      h("div", { class: "hero-copy" },
        h("div", { class: "kicker" }, "Tu música, libre"),
        h("h1", null, "Libera tu música. ", h("span", { class: "accent" }, "La pieza exacta,"), " sin malas copias."),
        h("p", { class: "lead" }, "Liberté lleva tus playlists de un servicio a otro eligiendo la misma grabación que tú tenías: " +
          "la versión de estudio de tu álbum, no lo primero que aparece al buscar."),
        h("div", { class: "nope", "aria-label": "Lo que Liberté descarta" },
          ["Videoclips", "Karaokes", "En vivo", "Covers", "Remixes", "Demos", "8-bit", "Sped up"].map((x) => h("span", null, x))),
        h("div", { class: "row" },
          h("a", { class: "btn large", href: "#/new" }, "Empezar una transferencia", icon("arrow")),
          transfers.length ? h("button", { class: "btn ghost large", onclick: () => mine.scrollIntoView({ behavior: "smooth", block: "start" }) }, "Ver las mías") : null)),
      h("div", { class: "demo", "aria-hidden": "true" },
        h("div", { class: "label" }, "Tu canción"),
        demoRow("", "", "Tu canción favorita", "Artista original · Álbum de estudio · 4:12"),
        h("div", { class: "demo-divider" }, icon("arrow", 16)),
        demoRow("win", "", "Tu canción favorita", "Artista original · Álbum de estudio · 4:12", h("span", { class: "badge high" }, icon("check", 12), "Exacta")),
        h("div", { class: "tags" }, h("span", { class: "tag good" }, "ISRC coincide"), h("span", { class: "tag good" }, "Mismo álbum"), h("span", { class: "tag good" }, "Misma duración")),
        demoRow("lose", "b", "Tu canción favorita (En vivo)", "Artista original · Gira 2009 · 5:03", h("span", { class: "tag bad" }, "En vivo")),
        demoRow("lose", "b", "Tu canción favorita", "Banda tributo · Grandes éxitos · 4:10", h("span", { class: "tag bad" }, "Cover")))),
    h("section", { class: "features" },
      feature("target", "La grabación exacta", "Identifica cada canción por su código ISRC y comprueba artista, título, álbum y duración al segundo antes de aceptarla."),
      feature("headphones", "Tú decides las dudosas", "Si no hay certeza, no elige por ti: te muestra las alternativas, las escuchas junto al original y decides."),
      feature("shield", "Todo queda en tu equipo", "Funciona en local. Tu sesión no sale de tu ordenador y siempre ves en qué cuenta se creará la playlist.")),
    h("div", { class: "section-head" }, h("h2", null, "Cómo funciona")),
    h("section", { class: "howsteps" },
      how(1, "Importa", "Exporta tu playlist a un archivo CSV y arrástralo. No hace falta cuenta de pago."),
      how(2, "Busca", "Liberté localiza la grabación exacta de cada canción. Puedes pausar y seguir después."),
      how(3, "Revisa", "Solo verás las dudosas. Compara, escucha y elige, o deja fuera las que no te convenzan."),
      how(4, "Crea", "Elige la cuenta de destino, confirma y descarga el informe de lo transferido.")),
    mine,
    transfers.length
      ? h("div", { class: "transfers" }, transfers.map(transferCard))
      : h("div", { class: "card empty" }, h("div", { class: "bubble" }, icon("music", 28)), h("h3", null, "Todavía no has transferido nada"),
          h("p", null, "Importa tu primera playlist: tarda un par de minutos."), h("a", { class: "btn", href: "#/new" }, "Importar una playlist"))
  );
}

const STATUS = {
  imported: ["neutral", "Lista para buscar"], searching: ["medium", "Buscando"], review: ["low", "En revisión"],
  creating: ["medium", "Creando playlist"], done: ["high", "Completada"], error: ["error", "Interrumpida"],
};
function mosaic(covers) {
  if (!covers || !covers.length) return h("div", { class: "mosaic one", "aria-hidden": "true" }, icon("music", 26));
  const imgs = covers.length >= 4 ? covers.slice(0, 4) : covers.slice(0, 1);
  return h("div", { class: "mosaic" + (imgs.length === 1 ? " one" : ""), "aria-hidden": "true" },
    imgs.map((u) => h("img", { src: u, alt: "", loading: "lazy", referrerpolicy: "no-referrer" })));
}
function transferCard(t) {
  const c = t.counts;
  let [cls, label] = STATUS[t.status] || STATUS.imported;
  if (t.status === "searching" && !t.searching) [cls, label] = ["neutral", "Búsqueda en pausa"];
  if (t.status === "review" && !c.to_review) [cls, label] = ["high", "Lista para crear"];
  const detail = c.searched < c.total ? `${nf.format(c.searched)} de ${nf.format(c.total)} buscadas`
    : t.status === "done" ? `${nf.format(c.added)} transferidas` : `${nf.format(c.ready)} listas · ${nf.format(c.to_review)} por decidir`;
  const cta = t.status === "done" ? "Ver informe" : c.searched < c.total ? "Continuar búsqueda" : c.to_review ? "Revisar" : "Crear playlist";
  return h("article", { class: "tcard" },
    h("div", { class: "tcard-top" }, mosaic(t.covers),
      h("div", { class: "grow stack tight" }, h("a", { class: "name", href: `#/t/${t.id}` }, t.name),
        h("div", { class: "sub num" }, `${nf.format(c.total)} canciones · ${detail}`))),
    propBar(c, true),
    h("div", { class: "row between" }, h("span", { class: "badge " + cls }, label),
      h("div", { class: "row", style: "gap:4px" },
        h("button", { class: "btn icon", "aria-label": `Eliminar ${t.name}`, title: "Eliminar", onclick: guard(async () => {
          const ok = await confirmDialog({ title: "¿Eliminar esta transferencia?", confirm: "Eliminar", danger: true,
            body: `«${t.name}» desaparecerá de Liberté. Si ya creaste la playlist en el destino, esa no se borra.` });
          if (!ok) return;
          await api(`/api/transfers/${t.id}`, { method: "DELETE" });
          toast("Transferencia eliminada.");
          route();
        }) }, icon("trash")),
        h("a", { class: "btn small" + (t.status === "done" ? " ghost" : ""), href: `#/t/${t.id}` }, cta))));
}

// ---------- 1. importar ----------
function viewNew() {
  let csvText = "";
  const name = h("input", { type: "text", id: "pl-name", placeholder: "Mi playlist", autocomplete: "off", maxlength: 150 });
  const file = h("input", { type: "file", accept: ".csv,text/csv", hidden: true });
  const dropLabel = h("p", { class: "sub" }, "o haz clic para elegirlo");
  const dropTitle = h("h3", null, "Arrastra aquí tu archivo CSV");
  const dropIcon = h("div", { class: "bubble", style: "width:56px;height:56px" }, icon("upload", 26));
  const submit = h("button", { class: "btn large", disabled: true }, "Importar y buscar", icon("arrow"));
  const drop = h("div", { class: "drop", role: "button", tabindex: "0", "aria-label": "Elegir archivo CSV" }, dropIcon, dropTitle, dropLabel, file);

  async function take(f) {
    if (!f) return;
    if (!/\.csv$/i.test(f.name) && f.type !== "text/csv") return toast("Ese archivo no es un CSV. Exporta la playlist desde Exportify.", true);
    csvText = await f.text();
    const rows = Math.max(0, csvText.trim().split("\n").length - 1);
    dropTitle.textContent = f.name;
    dropLabel.textContent = `Aproximadamente ${nf.format(rows)} canciones · haz clic para cambiarlo`;
    put(dropIcon, icon("check", 26));
    drop.classList.add("has");
    if (!name.value) name.value = f.name.replace(/\.csv$/i, "").replace(/_/g, " ");
    submit.disabled = false;
  }
  drop.addEventListener("click", () => file.click());
  drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); file.click(); } });
  file.addEventListener("click", (e) => e.stopPropagation());
  file.addEventListener("change", () => take(file.files[0]));
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); take(e.dataTransfer.files[0]); });
  const start = async (body) => {
    const t = await api("/api/transfers", { body });
    await api(`/api/transfers/${t.id}/search`, { method: "POST" });
    go(`#/t/${t.id}/search`);
  };
  submit.addEventListener("click", guard(async () => {
    submit.disabled = true;
    try { await start({ name: name.value, source: "exportify", csv: csvText }); } finally { submit.disabled = false; }
  }));

  const clientId = h("input", { type: "text", placeholder: "Client ID de tu app de Spotify", autocomplete: "off" });
  const plUrl = h("input", { type: "text", placeholder: "https://open.spotify.com/playlist/…", autocomplete: "off" });
  const spotifyBox = h("details", { class: "card" },
    h("summary", null, "Tengo Spotify Premium: importar directamente con la API"),
    h("div", { class: "stack" },
      h("div", { class: "notice info" }, icon("alert"), h("span", null, "Spotify solo permite usar su API si el dueño de la app de desarrollador tiene Premium. Si no es tu caso, usa el CSV: funciona igual de bien.")),
      h("ol", { class: "howto" },
        h("li", null, h("span", null, "Crea una app en developer.spotify.com/dashboard.")),
        h("li", null, h("span", null, "Añade como Redirect URI: ", h("code", null, `${location.origin}/spotify/callback`))),
        h("li", null, h("span", null, "Copia su Client ID aquí y conecta."))),
      h("label", { class: "field" }, "Client ID", clientId),
      h("div", { class: "row" }, h("button", { class: "btn ghost small", onclick: guard(async () => {
        const r = await api("/api/spotify/login", { body: { client_id: clientId.value } });
        window.open(r.url, "_blank", "noopener");
        toast("Autoriza en la pestaña nueva y vuelve aquí.");
      }) }, "Conectar con Spotify")),
      h("label", { class: "field" }, "Enlace de la playlist", plUrl),
      h("div", { class: "row" }, h("button", { class: "btn small", onclick: guard(() => start({ name: name.value, source: "spotify", playlist_url: plUrl.value })) }, "Importar desde Spotify"))));

  show(
    steps(null, "import"),
    pageHead("Importa tu playlist", "Necesitas la lista de canciones en un archivo CSV. Se obtiene en un minuto y no hace falta cuenta de pago."),
    h("div", { class: "stack" },
      h("div", { class: "grid2" },
        h("div", { class: "stack" }, drop, h("label", { class: "field", for: "pl-name" }, "Nombre de la playlist", name), h("div", { class: "row" }, submit)),
        h("div", { class: "card stack" }, h("h3", null, "Cómo conseguir el CSV"),
          h("ol", { class: "howto" },
            h("li", null, h("span", null, "Abre ", h("a", { href: "https://exportify.net", target: "_blank", rel: "noopener" }, "exportify.net"), " e inicia sesión con tu cuenta de Spotify.")),
            h("li", null, h("span", null, "Busca tu playlist en la lista y pulsa «Export».")),
            h("li", null, h("span", null, "Arrastra aquí el archivo que se descarga."))),
          h("p", { class: "dim" }, "El archivo incluye el código ISRC de cada canción, que es lo que permite encontrar la grabación exacta."))),
      spotifyBox));
}

// ---------- pasos ----------
function steps(t, current) {
  const order = ["import", "search", "review", "create", "report"];
  const labels = { import: "Importar", search: "Buscar", review: "Revisar", create: "Crear", report: "Informe" };
  const searched = t && t.counts.searched >= t.counts.total;
  const unlocked = { import: true, search: !!t, review: !!t && searched, create: !!t && searched, report: !!t && searched };
  const idx = order.indexOf(current);
  return h("nav", { "aria-label": "Pasos de la transferencia" }, h("ol", { class: "steps" }, order.map((s, i) => {
    const cls = (s === current ? "current" : i < idx ? "done" : "") + (unlocked[s] ? "" : " locked");
    const href = s === current || !unlocked[s] || s === "import" ? null : `#/t/${t.id}/${s}`;
    return h("li", { class: cls }, h(href ? "a" : "span", { class: "step", href, "aria-current": s === current ? "step" : null },
      h("span", { class: "n" }, i < idx ? icon("check", 16) : i + 1), h("span", { class: "txt" }, labels[s])));
  })));
}

async function viewTransfer(id, step) {
  const t = await api(`/api/transfers/${id}`);
  if (!step) {
    step = { imported: "search", searching: "search", review: t.counts.to_review ? "review" : "create", creating: "create", done: "report",
             error: t.playlist_id ? "create" : "search" }[t.status] || "search";
  }
  if (step !== "search" && t.counts.searched < t.counts.total) step = "search";
  const views = { search: viewSearch, review: viewReview, create: viewCreate, report: viewReport };
  return (views[step] || viewSearch)(t);
}

// ---------- 2. buscar ----------
function viewSearch(t) {
  const box = h("div", { class: "stack" });
  const feed = h("div", { class: "feed" });
  const mark = { at: Date.now(), n: t.counts.searched };

  function feedItem(r) {
    const tr = r.track, conf = r.state === "error" ? "error" : r.confidence || "none";
    return h("div", { class: "feed-item" }, cover((r.canonical || {}).cover || (r.chosen || {}).thumb, true),
      h("div", { class: "meta grow" }, h("div", { class: "t" }, tr.title), h("div", { class: "a" }, tr.artists.join(", "))),
      h("span", { class: "badge " + conf }, conf === "error" ? "Error" : CONF[conf]));
  }
  let lastTop = null;
  async function drawFeed() {
    const items = await api(`/api/transfers/${t.id}/recent`);
    const top = items.length ? items[0].id : null;
    if (top === lastTop && feed.childElementCount) return;      // sin novedades: no repintar
    lastTop = top;
    put(feed, items.length ? items.map(feedItem) : h("p", { class: "dim" }, "Aquí irán apareciendo las canciones encontradas."));
  }
  function draw(t) {
    const c = t.counts, done = c.searched >= c.total && !t.searching;
    const pct = c.total ? Math.floor((c.searched / c.total) * 100) : 0;
    const rate = (c.searched - mark.n) / Math.max(1, (Date.now() - mark.at) / 1000);
    const eta = t.searching && rate > 0 && c.searched - mark.n >= 8 ? human((c.total - c.searched) / rate) : "";
    put(box,
      steps(t, "search"),
      pageHead(done ? "Búsqueda terminada" : t.searching ? "Buscando la grabación exacta de cada canción" : "Búsqueda en pausa", t.name),
      h("div", { class: "split" },
        h("div", { class: "stack" },
          h("div", { class: "card stack" },
            h("div", { class: "row between", style: "align-items:end" },
              h("div", { class: "bignum" }, nf.format(c.searched), h("small", null, ` / ${nf.format(c.total)}`)),
              h("div", { class: "sub num", style: "text-align:right" }, h("div", { style: "font-weight:800;color:var(--text);font-size:1.1rem" }, `${pct} %`),
                eta ? `Quedan unos ${eta}` : done ? "Completado" : t.searching ? "Calculando…" : "En pausa")),
            h("div", { class: "progress" + (t.searching ? " live" : ""), role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100, "aria-label": "Progreso de la búsqueda" }, h("i", { style: `width:${pct}%` })),
            h("p", { class: "dim" }, done ? "Todo queda guardado: puedes cerrar la aplicación y volver cuando quieras."
              : "Puedes cerrar la aplicación y seguir después: lo ya buscado no se repite.")),
          tiles(c),
          c.errors ? h("div", { class: "notice err" }, icon("alert"), h("span", null, `${c.errors} canciones no se pudieron buscar por un fallo de red. Pulsa «Reintentar» para buscarlas de nuevo.`)) : null,
          h("div", { class: "row" },
            done && !c.errors ? h("a", { class: "btn large", href: c.to_review ? `#/t/${t.id}/review` : `#/t/${t.id}/create` }, c.to_review ? `Revisar ${c.to_review} canciones` : "Continuar", icon("arrow")) : null,
            t.searching ? h("button", { class: "btn ghost", onclick: guard(async () => draw(await api(`/api/transfers/${t.id}/pause`, { method: "POST" }))) }, icon("pause"), "Pausar") : null,
            !t.searching && (c.searched < c.total || c.errors) ? h("button", { class: "btn", onclick: guard(async () => {
              const cur = await api(`/api/transfers/${t.id}/search`, { method: "POST" });
              mark.at = Date.now(); mark.n = cur.counts.searched;
              draw(cur); start();
            }) }, icon(c.errors && c.searched >= c.total ? "refresh" : "play"), c.errors && c.searched >= c.total ? "Reintentar" : "Reanudar") : null,
            done && c.errors ? h("a", { class: "btn ghost", href: `#/t/${t.id}/review` }, "Continuar de todos modos") : null)),
        h("div", { class: "card stack" }, h("div", { class: "label" }, done ? "Últimas canciones" : "En directo"), feed)));
  }
  function start() {
    poll(guard(async () => {
      const cur = await api(`/api/transfers/${t.id}`);
      draw(cur); drawFeed();
      if (!cur.searching) stopPoll();
    }), 1200);
  }
  show(box);
  draw(t);
  guard(drawFeed)();
  if (t.searching) start();
}

// ---------- 3. revisar ----------
function viewReview(t) {
  const state = { filter: t.counts.to_review ? "pending" : "all", q: "", offset: 0, limit: 40 };
  const list = h("div", { class: "list" });
  const head = h("div");
  const chipsBox = h("div", { class: "chips", role: "group", "aria-label": "Filtrar canciones" });
  const bulk = h("div");
  const pager = h("div", { class: "pager" });
  const search = h("input", { type: "search", placeholder: "Buscar canción o artista", "aria-label": "Buscar canción o artista" });
  const bar = h("div", { class: "toolbar" }, chipsBox, h("div", { class: "searchbox" }, icon("search", 16), search));
  let debounce;
  search.addEventListener("input", () => { clearTimeout(debounce); debounce = setTimeout(() => { state.q = search.value; state.offset = 0; load(); }, 250); });

  async function refresh() {
    t = await api(`/api/transfers/${t.id}`);
    const c = t.counts;
    const chip = (key, label, n) => h("button", { class: "chip" + (state.filter === key ? " on" : ""), "aria-pressed": String(state.filter === key),
      onclick: () => { state.filter = key; state.offset = 0; refresh(); load(); } }, label, h("span", { class: "c" }, nf.format(n)));
    put(head,
      steps(t, "review"),
      h("div", { class: "row between", style: "align-items:end;margin-bottom:20px" },
        h("div", { class: "page-head", style: "margin:0" },
          h("h2", null, c.to_review ? `${c.to_review} ${c.to_review === 1 ? "canción necesita" : "canciones necesitan"} tu decisión` : "Todo revisado"),
          h("p", { class: "sub" }, `${nf.format(c.ready)} canciones listas para transferir. Las exactas y probables entran solas; las dudosas, solo si las confirmas.`)),
        h("a", { class: "btn", href: `#/t/${t.id}/create` }, "Continuar", icon("arrow"))),
      h("div", { class: "stack tight", style: "margin-bottom:8px" }, propBar(c), legend(c)));
    put(chipsBox, chip("pending", "Por decidir", c.to_review), chip("low", "Dudosas", c.low), chip("none", "No encontradas", c.none),
      chip("medium", "Probables", c.medium), chip("high", "Exactas", c.high), chip("all", "Todas", c.total));
    const bulkBtn = (label, action, title, body, confirm, danger) => h("button", { class: "btn ghost small", onclick: guard(async () => {
      if (!(await confirmDialog({ title, body, confirm, danger }))) return;
      const r = await api(`/api/transfers/${t.id}/bulk`, { body: { action } });
      toast(`${r.changed} ${r.changed === 1 ? "canción actualizada" : "canciones actualizadas"}.`);
      await refresh(); load();
    }) }, label);
    const decided = c.skipped > 0 || c.ready > c.high + c.medium;
    put(bulk, c.low_pending || c.to_review || decided ? h("div", { class: "bulk" }, h("span", { class: "label" }, "En lote"),
      c.low_pending ? bulkBtn(`Incluir las ${c.low_pending} dudosas`, "confirm_low", "¿Incluir todas las dudosas?",
        "Se añadirán con la propuesta actual. Pueden ser otra edición de la canción: lo recomendable es escucharlas antes.", "Incluirlas") : null,
      c.to_review ? bulkBtn(`Omitir las ${c.to_review} pendientes`, "skip_pending", "¿Omitir todas las pendientes?",
        "No se añadirán a la playlist. Seguirán apareciendo en el informe para que puedas buscarlas a mano.", "Omitirlas") : null,
      decided ? bulkBtn("Deshacer mis decisiones", "reset", "¿Deshacer todas tus decisiones?",
        "Las canciones que confirmaste, cambiaste u omitiste volverán a su estado automático.", "Deshacer", true) : null) : null);
  }

  const load = guard(async () => {
    const res = await api(`/api/transfers/${t.id}/tracks?filter=${state.filter}&q=${encodeURIComponent(state.q)}&offset=${state.offset}&limit=${state.limit}`);
    put(list, res.items.length ? res.items.map((r) => trackRow(r, refresh)) :
      h("div", { class: "card empty" }, h("div", { class: "bubble" }, icon(state.q ? "search" : "check", 28)),
        h("h3", null, state.q ? "Ninguna canción coincide con la búsqueda" : state.filter === "pending" ? "No queda nada por decidir" : "No hay canciones en este grupo"),
        state.filter === "pending" && !state.q ? h("a", { class: "btn", href: `#/t/${t.id}/create` }, "Continuar a crear la playlist") : null));
    const pages = Math.ceil(res.total / state.limit), page = state.offset / state.limit + 1;
    const turn = (d) => () => { state.offset += d * state.limit; load(); window.scrollTo(0, 0); };
    put(pager, pages > 1 ? [
      h("button", { class: "btn ghost small", disabled: page <= 1, onclick: turn(-1) }, "Anterior"),
      h("span", { class: "sub num" }, `Página ${page} de ${pages}`),
      h("button", { class: "btn ghost small", disabled: page >= pages, onclick: turn(1) }, "Siguiente")] : null);
  });

  show(head, bar, bulk, list, pager);
  refresh();
  load();
}

function trackRow(row, onChange) {
  const box = h("div", { class: "track" });
  const ui = { alts: false, compare: null };
  const decide = guard(async (body) => { row = await api(`/api/tracks/${row.id}/decision`, { body }); draw(); onChange(); });

  function draw() {
    const tr = row.track, ch = row.chosen, canon = row.canonical || {};
    const skipped = row.decision === "skipped", mine = row.decision === "confirmed" || row.decision === "changed";
    const conf = row.state === "error" ? "error" : row.confidence || "none";
    const linkCls = skipped ? "" : mine ? "high" : conf === "error" ? "none" : conf;
    const badge = skipped ? h("span", { class: "badge neutral" }, "Omitida")
      : mine ? h("span", { class: "badge high" }, icon("check", 12), "Elegida por ti")
      : h("span", { class: "badge " + conf }, conf === "error" ? "Error de red" : CONF[conf]);
    const alts = (row.alternatives || []).filter((a) => !ch || a.id !== ch.id);
    box.className = "track" + (skipped ? " skipped" : mine ? " decided" : "");
    const btn = (cls, ico, label, fn, extra) => h("button", { class: "btn small " + cls, onclick: fn, ...(extra || {}) }, ico ? icon(ico, 16) : null, label);
    put(box,
      h("div", { class: "pair" },
        h("div", { class: "side" }, cover(canon.cover),
          h("div", { class: "meta" }, h("div", { class: "label" }, "Tu canción"), h("div", { class: "t" }, tr.title),
            h("div", { class: "a" }, metaLine(tr.artists.join(", "), tr.album, mmss(tr.duration_s))))),
        h("div", { class: "link " + linkCls, "aria-hidden": "true" }, icon(skipped ? "skip" : mine ? "check" : CONF_ICON[conf], 16)),
        ch ? h("div", { class: "side" }, cover(ch.thumb),
              h("div", { class: "meta" }, h("div", { class: "label" }, "En el destino"), h("div", { class: "t" }, ch.title),
                h("div", { class: "a" }, metaLine(ch.artists.join(", "), ch.album, mmss(ch.duration_s)))))
           : h("div", { class: "side" }, h("div", { class: "cover", "aria-hidden": "true" }, icon("question", 22)),
              h("div", { class: "meta" }, h("div", { class: "label" }, "En el destino"),
                h("div", { class: "t" }, row.state === "error" ? "No se pudo buscar" : "No está la grabación exacta"),
                h("div", { class: "a" }, row.error || (alts.length ? "Hay versiones parecidas: mira las alternativas." : "No hay resultados parecidos.")))),
        badge),
      h("div", { class: "track-foot" },
        h("div", { class: "tags" }, ch ? ch.reasons.map((r) => reasonTag(r, ch)) : null),
        h("div", { class: "actions" },
          ch && !skipped && row.confidence === "low" && !row.decision ? btn("", "check", "Es esta, incluirla", () => decide({ action: "confirm" })) : null,
          ch ? btn("ghost", "headphones", "Escuchar y comparar", () => { ui.compare = ui.compare === ch.id ? null : ch.id; draw(); }, { "aria-expanded": String(ui.compare === ch.id) }) : null,
          btn("ghost", "sliders", ui.alts ? "Ocultar alternativas" : `Alternativas (${alts.length})`, () => { ui.alts = !ui.alts; draw(); }, { "aria-expanded": String(ui.alts) }),
          skipped || row.decision ? btn("text", "undo", "Deshacer", () => decide({ action: "reset" })) : btn("text", "skip", "Omitir", () => decide({ action: "skip" })))),
      ui.compare ? comparePanel(row, ui.compare) : null,
      ui.alts ? altsPanel(alts) : null);
  }

  function altsPanel(alts) {
    const url = h("input", { type: "text", placeholder: "Pega el enlace de la canción correcta en YouTube Music", "aria-label": "Enlace de la canción correcta" });
    return h("div", { class: "panel" },
      h("div", { class: "label" }, alts.length ? "Otras candidatas" : "No hay más candidatas"),
      alts.map((a) => h("div", { class: "alt" }, cover(a.thumb, true),
        h("div", { class: "grow meta" }, h("div", { class: "t" }, a.title),
          h("div", { class: "a" }, metaLine(a.artists.join(", "), a.album, mmss(a.duration_s))),
          h("div", { class: "tags", style: "margin-top:4px" }, a.reasons.map((r) => reasonTag(r, a)))),
        h("button", { class: "btn icon", "aria-label": `Escuchar ${a.title}`, title: "Escuchar", onclick: () => { ui.compare = ui.compare === a.id ? null : a.id; draw(); } }, icon("headphones")),
        h("button", { class: "btn small", onclick: () => { ui.compare = null; decide({ action: "choose", candidate_id: a.id }); } }, "Elegir"))),
      h("div", { class: "row", style: "margin-top:8px" }, h("div", { class: "grow", style: "min-width:220px" }, url),
        h("button", { class: "btn ghost small", onclick: () => decide({ action: "choose", url: url.value }) }, "Usar este enlace")));
  }

  draw();
  return box;
}

function comparePanel(row, candId) {
  const audio = h("audio", { controls: true, preload: "none" });
  const note = h("p", { class: "dim" }, "Cargando el fragmento original…");
  api(`/api/tracks/${row.id}/preview`).then((r) => {
    if (r.url) { audio.src = r.url; note.textContent = "Fragmento de 30 s de la grabación que tenías."; }
    else { audio.remove(); note.textContent = "No hay fragmento disponible del original."; }
  }).catch(() => { audio.remove(); note.textContent = "No se pudo cargar el fragmento del original."; });
  const id = encodeURIComponent(candId);
  return h("div", { class: "compare" },
    h("div", null, h("div", { class: "label" }, "Original"), audio, note),
    h("div", null, h("div", { class: "label" }, "Candidata en el destino"),
      h("iframe", { src: `https://www.youtube-nocookie.com/embed/${id}`, title: "Candidata en el destino", allow: "encrypted-media", referrerpolicy: "strict-origin-when-cross-origin", loading: "lazy" }),
      h("a", { class: "btn text small", style: "justify-self:start", href: `https://music.youtube.com/watch?v=${id}`, target: "_blank", rel: "noopener" }, icon("external", 16), "Abrir en YouTube Music")));
}

// ---------- 4. crear ----------
async function viewCreate(t) {
  if (t.creating || t.status === "done") return viewCreating(t);
  const box = h("div");
  show(steps(t, "create"), box);
  const st = { account: null, includeLow: false };
  const name = h("input", { type: "text", value: t.name, id: "dest-name", autocomplete: "off", maxlength: 150 });
  let sync = () => {};
  name.addEventListener("input", () => sync());

  async function draw() {
    stopPoll();
    const yt = await api("/api/yt/status");
    if (!yt.connected) return drawConnect(yt.login);
    let accounts;
    try { accounts = await api(`/api/transfers/${t.id}/accounts`); }
    catch (e) { return drawConnect({ state: "error", message: e.message }); }
    t = await api(`/api/transfers/${t.id}`);
    const c = t.counts;
    const resumed = !!(t.playlist_id && t.account);
    if (resumed) st.account = accounts.find((a) => a.index === t.account.index) || null;
    const total = () => Math.max(0, c.ready + (st.includeLow ? c.low_pending : 0) - c.added);
    const btn = h("button", { class: "btn large block", disabled: true });
    const recap = h("dl", { class: "recap" });
    sync = () => {
      btn.disabled = !st.account || total() <= 0;
      put(btn, st.account ? (resumed ? "Continuar la creación" : "Crear la playlist") : "Elige una cuenta");
      const line = (k, v) => h("div", null, h("dt", null, k), h("dd", null, v));
      const undecided = c.to_review - (st.includeLow ? c.low_pending : 0);
      put(recap, line("Playlist", name.value || t.name), line("Cuenta", st.account ? st.account.name : "Sin elegir"),
        line(resumed ? "Canciones que faltan" : "Canciones", nf.format(total())), line("Visibilidad", "Privada"),
        undecided > 0 ? line("Sin decidir (no se añaden)", nf.format(undecided)) : null);
    };
    const cards = accounts.map((a) => {
      const disabled = resumed && t.account.index !== a.index;
      const input = h("input", { type: "radio", name: "account", value: a.index, checked: st.account && st.account.index === a.index, disabled });
      const card = h("label", { class: "account" + (input.checked ? " on" : "") + (disabled ? " off" : "") }, input,
        a.photo ? h("img", { class: "avatar", src: a.photo, alt: "", referrerpolicy: "no-referrer" }) : h("div", { class: "avatar" }, icon("user", 22)),
        h("div", { class: "grow" }, h("div", { style: "font-weight:700" }, a.name), h("div", { class: "sub" }, a.handle || "Sin canal")),
        h("span", { class: "tick", "aria-hidden": "true" }, icon("check", 14)));
      input.addEventListener("change", () => { st.account = a; cards.forEach((x) => x.classList.remove("on")); card.classList.add("on"); sync(); });
      return card;
    });
    const low = h("input", { type: "checkbox", checked: st.includeLow });
    low.addEventListener("change", () => { st.includeLow = low.checked; sync(); });
    btn.addEventListener("click", guard(async () => {
      const strong = (x) => h("b", { style: "color:var(--text)" }, x);
      const ok = await confirmDialog({
        title: resumed ? "¿Continuar la creación?" : "¿Crear la playlist?", confirm: resumed ? "Continuar" : "Crear playlist",
        body: h("p", { class: "sub" }, resumed ? "Se añadirán " : `Se creará «${name.value || t.name}» con `, strong(`${nf.format(total())} canciones`),
          " en la cuenta de ", strong(st.account.name), st.account.handle ? ` (${st.account.handle})` : "", ". La playlist será privada.") });
      if (!ok) return;
      btn.disabled = true;
      t = await api(`/api/transfers/${t.id}/create`, { body: { account_index: st.account.index, name: name.value, include_low: st.includeLow } });
      viewCreating(t);
    }));
    put(box,
      pageHead("¿En qué cuenta la creamos?", "Tu sesión tiene estas cuentas. La playlist se creará solo en la que elijas."),
      h("div", { class: "split" },
        h("div", { class: "stack" },
          resumed ? h("div", { class: "notice" }, icon("alert"), h("span", null, `Esta playlist ya se empezó a crear en la cuenta de ${t.account.name}. Se continuará ahí, sin duplicar lo ya añadido.`)) : null,
          t.status === "error" && !resumed && t.error ? h("div", { class: "notice err" }, icon("alert"), h("span", null, "El intento anterior no pudo completarse. Puedes volver a intentarlo.")) : null,
          h("div", { class: "accounts", role: "radiogroup", "aria-label": "Cuenta de destino" }, cards),
          h("div", { class: "row" }, h("button", { class: "btn text small", onclick: guard(async () => {
            if (!(await confirmDialog({ title: "¿Cerrar esta sesión?", body: "Liberté olvidará la sesión guardada y tendrás que volver a iniciarla.", confirm: "Cerrar sesión" }))) return;
            await api("/api/yt/logout", { method: "POST" }); st.account = null; draw();
          }) }, icon("refresh", 16), "Usar otra sesión")),
          h("label", { class: "field", for: "dest-name" }, "Nombre de la playlist", name),
          c.low_pending ? h("label", { class: "check" }, low, h("span", null, `Incluir también las ${c.low_pending} dudosas que no he revisado`,
            h("div", { class: "dim" }, "Recomendado: revísalas antes. Pueden ser otra edición de la canción."))) : null,
          c.to_review ? h("p", { class: "sub" }, h("a", { href: `#/t/${t.id}/review` }, `Quedan ${c.to_review} canciones por decidir`), ". Las que no decidas no se añadirán.") : null),
        h("div", { class: "card stack summary" }, h("h3", null, "Resumen"), recap, btn,
          h("p", { class: "dim", style: "font-size:.82rem" }, "Antes de crear nada te pediremos confirmación."))));
    sync();
  }

  function drawConnect(login) {
    const waiting = login && (login.state === "starting" || login.state === "waiting");
    const paste = h("textarea", { placeholder: "Pega aquí lo copiado", "aria-label": "Datos de sesión copiados" });
    put(box,
      pageHead("Conecta tu cuenta de YouTube Music", "Se abrirá una ventana del navegador: inicia sesión como siempre y Liberté hará el resto."),
      h("div", { class: "split" },
        h("div", { class: "stack" },
          login && login.state === "error" ? h("div", { class: "notice err" }, icon("alert"), h("span", null, login.message)) : null,
          h("div", { class: "card stack" },
            waiting ? h("div", { class: "row" }, h("div", { class: "spinner" }), h("div", { class: "grow" }, h("div", { style: "font-weight:700" }, login.message || "Abriendo el navegador…"),
                h("div", { class: "sub" }, "Esta pantalla avanzará sola cuando termines.")))
              : h("div", { class: "row" }, h("div", { class: "bubble" }, icon("user", 22)), h("div", { class: "grow" }, h("div", { style: "font-weight:700" }, "Inicio de sesión guiado"),
                h("div", { class: "sub" }, "No tendrás que copiar nada: solo iniciar sesión."))),
            h("div", { class: "row" },
              waiting ? h("button", { class: "btn ghost", onclick: guard(async () => { await api("/api/yt/login/cancel", { method: "POST" }); draw(); }) }, "Cancelar")
                : h("button", { class: "btn large", onclick: guard(async () => { await api("/api/yt/login", { method: "POST" }); drawConnect({ state: "starting" }); watch(); }) }, "Iniciar sesión en una ventana"))),
          h("details", { class: "card" }, h("summary", null, "¿No se abre la ventana? Conectar pegando los datos de sesión"),
            h("div", { class: "stack" },
              h("ol", { class: "howto" },
                h("li", null, h("span", null, "Abre music.youtube.com en tu navegador con la sesión iniciada.")),
                h("li", null, h("span", null, "Pulsa F12, entra en la pestaña «Red» (Network) y recarga la página.")),
                h("li", null, h("span", null, "Escribe «browse» en el filtro, haz clic derecho en una de las peticiones y elige Copiar → Copiar como cURL.")),
                h("li", null, h("span", null, "Pega aquí el resultado."))),
              paste,
              h("div", { class: "row" }, h("button", { class: "btn ghost small", onclick: guard(async () => { await api("/api/yt/paste", { body: { text: paste.value } }); toast("Cuenta conectada."); draw(); }) }, "Conectar"))))),
        h("div", { class: "card stack" }, h("div", { class: "bubble" }, icon("shield", 22)), h("h3", null, "Tu sesión, solo en tu equipo"),
          h("p", { class: "sub" }, "Liberté guarda la sesión en un archivo local protegido y la usa únicamente para crear tu playlist."),
          h("p", { class: "sub" }, "Después verás todas las cuentas de esa sesión y elegirás en cuál crearla. Nada se crea sin tu confirmación."))));
  }

  function watch() {
    poll(guard(async () => {
      const s = await api("/api/yt/status");
      if (s.connected || !["starting", "waiting"].includes(s.login.state)) { stopPoll(); draw(); }
      else drawConnect(s.login);
    }), 1500);
  }

  await draw();
  const s = await api("/api/yt/status");
  if (!s.connected && ["starting", "waiting"].includes(s.login.state)) watch();
}

function viewCreating(t) {
  const box = h("div", { class: "stack" });
  function draw(t) {
    if (t.status === "done" && !t.creating) { stopPoll(); return go(`#/t/${t.id}/report`); }
    if (!t.creating) { stopPoll(); return viewCreate(t); }
    const c = t.counts, pct = c.ready ? Math.min(100, Math.round((c.added / Math.max(c.added, c.ready)) * 100)) : 0;
    put(box, steps(t, "create"),
      pageHead("Creando tu playlist", t.account ? `En la cuenta de ${t.account.name}. No cierres la aplicación.` : ""),
      h("div", { class: "card stack" }, h("div", { class: "bignum" }, nf.format(c.added), h("small", null, " canciones añadidas")),
        h("div", { class: "progress live", role: "progressbar", "aria-valuenow": pct, "aria-valuemin": 0, "aria-valuemax": 100, "aria-label": "Progreso de la creación" }, h("i", { style: `width:${pct}%` }))));
  }
  show(box);
  draw(t);
  poll(guard(async () => draw(await api(`/api/transfers/${t.id}`))), 1000);
}

// ---------- informe ----------
async function viewReport(t) {
  if (t.status === "done" && location.hash.endsWith("/create")) return go(`#/t/${t.id}/report`);
  const rep = await api(`/api/transfers/${t.id}/report`);
  const r = rep.resumen, n = (k) => r[k] || 0;
  const created = t.status === "done";
  const tile = (cls, v, label) => h("div", { class: "tile " + cls }, h("b", null, nf.format(v)), h("span", null, label));
  const pending = rep.canciones.filter((x) => !["transferida", "lista para transferir"].includes(x.estado));
  const st = { filter: "todas" };
  const list = h("div", { class: "list" });
  const chips = h("div", { class: "chips" });
  const cls = { "no encontrada": "none", omitida: "neutral", "dudosa sin confirmar": "low" };
  function draw() {
    const groups = [["todas", "Todas", pending.length], ["dudosa sin confirmar", "Dudosas", n("dudosa sin confirmar")],
                    ["no encontrada", "No encontradas", n("no encontrada")], ["omitida", "Omitidas", n("omitida")]].filter((g) => g[2]);
    put(chips, groups.length > 2 ? groups.map(([k, label, count]) => h("button", { class: "chip" + (st.filter === k ? " on" : ""), "aria-pressed": String(st.filter === k),
      onclick: () => { st.filter = k; draw(); } }, label, h("span", { class: "c" }, count))) : null);
    const rows = pending.filter((x) => st.filter === "todas" || x.estado === st.filter);
    put(list, rows.map((x) => h("div", { class: "alt card flat", style: "padding:12px 16px" },
      h("div", { class: "grow meta" }, h("div", { class: "t" }, x.titulo), h("div", { class: "a" }, metaLine(x.artistas, x.album))),
      h("span", { class: "badge " + (cls[x.estado] || "neutral") }, cap(x.estado)))));
  }
  const done = created ? n("transferida") : n("lista para transferir");
  const pct = rep.canciones.length ? Math.round((done / rep.canciones.length) * 100) : 0;
  show(
    steps(t, "report"),
    h("div", { class: "row", style: "gap:18px;margin-bottom:24px;align-items:center" },
      h("div", { class: "bubble" + (created ? "" : " warn"), style: "width:60px;height:60px" }, icon(created ? "check" : "alert", 30)),
      h("div", { class: "page-head grow", style: "margin:0" }, h("h2", null, created ? "Tu música ya está libre" : "Informe de la transferencia"),
        h("p", { class: "sub" }, created && t.account ? `«${t.name}» se creó en la cuenta de ${t.account.name} con el ${pct} % de tus canciones.` : "La playlist todavía no se ha creado."))),
    h("div", { class: "stack" },
      h("div", { class: "tiles" }, tile("high", done, created ? "Transferidas" : "Listas para transferir"),
        tile("low", n("dudosa sin confirmar"), "Dudosas sin confirmar"), tile("none", n("no encontrada"), "No encontradas"), tile("", n("omitida"), "Omitidas por ti")),
      h("div", { class: "row" },
        created && t.playlist_url ? h("a", { class: "btn", href: t.playlist_url, target: "_blank", rel: "noopener" }, icon("external"), "Abrir la playlist")
          : h("a", { class: "btn", href: `#/t/${t.id}/create` }, "Crear la playlist", icon("arrow")),
        h("a", { class: "btn ghost", href: `/api/transfers/${t.id}/report?format=csv` }, icon("download"), "Informe en CSV"),
        h("a", { class: "btn ghost", href: `/api/transfers/${t.id}/report?format=download` }, icon("download"), "Informe en JSON")),
      h("div", { class: "section-head", style: "margin-top:24px" }, h("h3", null, `Canciones que no se transfirieron (${pending.length})`), chips),
      pending.length ? list : h("div", { class: "card empty" }, h("div", { class: "bubble" }, icon("check", 28)), h("p", null, "Se transfirieron todas las canciones."))));
  draw();
}

route();
