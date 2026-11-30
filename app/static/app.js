// Pinta el feed a partir de noticias.json: filtros, búsqueda, orden, agrupación por día
// y "cargar más". Todo en el navegador; la web es estática (GitHub Pages).
"use strict";

const PAGINA = 20; // bloques por página (una tarjeta o un grupo de nombramientos)
const MAX_CITAS = 3;
const TIPOS = { normas: "Normas", nombramientos: "Nombramientos", consejo: "Consejo de Ministros", parlamento: "Parlamento" };
const ORDEN_TIPO = { consejo: 0, parlamento: 1, normas: 2, nombramientos: 3 };
const ENLACE_PRINCIPAL = { boe: "Leer en el BOE", senado: "Ver tramitación", moncloa: "Ver en La Moncloa" };
const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre"];
const ICONO = {
  externo: '<svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true"><path fill="currentColor" d="M14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7ZM19 19H5V5h7V3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7h-2v7Z"/></svg>',
  vacio: '<svg viewBox="0 0 24 24" width="40" height="40" aria-hidden="true"><path fill="currentColor" d="M20 3H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2Zm0 16H4V5h16v14ZM6 7h12v3H6V7Zm0 5h5v2H6v-2Zm0 3h5v2H6v-2Zm7-3h5v5h-5v-5Z"/></svg>',
};

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const normalizar = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

// "Hoy" según la hora de Madrid, como YYYY-MM-DD
const hoyMadrid = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(new Date());
const restarDias = (iso, n) => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };

function fechaLarga(iso) {
  const d = new Date(iso + "T12:00:00Z");
  let t = `${DIAS[d.getUTCDay()]}, ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]}`;
  if (iso.slice(0, 4) !== hoyMadrid().slice(0, 4)) t += ` de ${iso.slice(0, 4)}`;
  return t;
}

function fechaTitulo(iso) {
  const hoy = hoyMadrid();
  if (iso === hoy) return "Hoy";
  if (iso === restarDias(hoy, 1)) return "Ayer";
  const t = fechaLarga(iso);
  return t.charAt(0).toUpperCase() + t.slice(1);
}

function hace(isoUtc) {
  const s = (Date.now() - new Date(isoUtc).getTime()) / 1000;
  if (s < 90) return "hace un momento";
  if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
  if (s < 86400) return `hace ${Math.floor(s / 3600)} h`;
  const d = Math.floor(s / 86400);
  return d === 1 ? "hace 1 día" : `hace ${d} días`;
}

// ---------- estado (sincronizado con la URL) ----------

const estado = { tipo: "", q: "", dias: 7, orden: "recientes", mostrados: PAGINA };
let datos = { items: [], dias: {}, niveles: {} };
let filtrados = [];

function leerURL() {
  const p = new URLSearchParams(location.search);
  estado.tipo = TIPOS[p.get("tipo")] ? p.get("tipo") : "";
  estado.q = p.get("q") || "";
  estado.dias = ["0", "1", "7", "30"].includes(p.get("dias")) ? Number(p.get("dias")) : 7;
  estado.orden = p.get("orden") === "antiguas" ? "antiguas" : "recientes";
}

function escribirURL() {
  const p = new URLSearchParams();
  if (estado.tipo) p.set("tipo", estado.tipo);
  if (estado.q) p.set("q", estado.q);
  if (estado.dias !== 7) p.set("dias", estado.dias);
  if (estado.orden !== "recientes") p.set("orden", estado.orden);
  const qs = p.toString();
  history.replaceState(null, "", (qs ? `?${qs}` : location.pathname) + location.hash);
}

function sincronizarFormulario() {
  const f = $("#filtros");
  f.q.value = estado.q;
  const tipo = f.querySelector(`input[name=tipo][value="${estado.tipo}"]`);
  if (tipo) tipo.checked = true;
  f.querySelector(`input[name=dias][value="${estado.dias}"]`).checked = true;
  $("#orden-texto").textContent = estado.orden === "antiguas" ? "Antiguas" : "Recientes";
}

// ---------- filtrado ----------

function filtrar() {
  const desde = estado.dias ? restarDias(hoyMadrid(), estado.dias - 1) : "";
  const terminos = normalizar(estado.q).split(/\s+/).filter(Boolean);
  filtrados = datos.items.filter((it) => {
    if (estado.tipo && it.tipo !== estado.tipo) return false;
    if (desde && it.fecha < desde) return false;
    if (terminos.length) {
      const texto = it._busqueda ??= normalizar([it.titular, it.titulo, it.org, it.resumen, it.ia?.resumen].join(" "));
      return terminos.every((t) => texto.includes(t));
    }
    return true;
  });
  const dir = estado.orden === "antiguas" ? 1 : -1;
  filtrados.sort((a, b) => (a.fecha < b.fecha ? -dir : a.fecha > b.fecha ? dir : 0)
    || ORDEN_TIPO[a.tipo] - ORDEN_TIPO[b.tipo]
    || (b.ia?.relevancia === "alta") - (a.ia?.relevancia === "alta")
    || (a.id < b.id ? -1 : 1));
}

// Agrupa por día. En la vista general (sin tipo ni búsqueda), los nombramientos de cada día
// se juntan en un único bloque desplegable.
function bloques() {
  const agrupar = !estado.tipo && !estado.q;
  const dias = [];
  for (const it of filtrados) {
    let dia = dias[dias.length - 1];
    if (!dia || dia.fecha !== it.fecha) dias.push(dia = { fecha: it.fecha, total: 0, bloques: [], cargos: null });
    dia.total++;
    if (agrupar && it.tipo === "nombramientos") {
      if (!dia.cargos) dia.bloques.push(dia.cargos = { grupo: [] });
      dia.cargos.grupo.push(it);
    } else {
      dia.bloques.push({ item: it });
    }
  }
  return dias;
}

// ---------- pintado ----------

function htmlEsencial(fecha) {
  const rd = datos.dias[fecha];
  if (!rd || estado.q || estado.tipo) return "";
  const puntos = rd.puntos.map((p) => {
    const citas = p.fuentes.slice(0, MAX_CITAS).map((f) =>
      `<a class="cita" href="${esc(f.url)}" target="_blank" rel="noopener" title="${esc(f.titulo)}">${esc(f.fuente)}</a>`).join("");
    const resto = p.fuentes.length - MAX_CITAS;
    const mas = resto > 0
      ? `<span class="cita cita-mas" title="${esc(p.fuentes.slice(MAX_CITAS).map((f) => f.titulo).join("\n"))}">+${resto}</span>` : "";
    return `<li><span>${esc(p.texto)}</span> <span class="citas">${citas}${mas}</span></li>`;
  }).join("");
  return `<section class="esencial" aria-label="Lo esencial del día">
    <p class="esencial-et">Lo esencial <span class="marca-ia">Resumen IA</span></p>
    <h3>${esc(rd.titular)}</h3>
    <ol>${puntos}</ol>
    <p class="nota-ia">Generado con IA a partir de las publicaciones oficiales del día. Comprueba los detalles en las fuentes enlazadas.</p>
  </section>`;
}

function htmlNota(it) {
  const [refNombre, refFecha] = (it.ref || "").split(" · ");
  const antetitulo = `<i class="dot"></i>${esc(TIPOS[it.tipo])}${refNombre ? `<span class="sep">·</span><span class="ref">${esc(refNombre)}</span>` : ""}`;
  const etiquetas = `<span class="nivel n${it.nivel}">${esc(datos.niveles[it.nivel] || "")}</span>`
    + (it.ia?.relevancia === "alta" ? '<span class="destacado">Destacado</span>' : "");

  let cuerpo = "";
  if (it.ia) {
    cuerpo = `<p class="cuerpo"><span class="marca-ia">IA</span>${esc(it.ia.resumen)}</p>`;
    if (it.ia.puntos.length) {
      cuerpo += `<details class="puntos"><summary>Puntos clave <span class="n">${it.ia.puntos.length}</span></summary>
        <ul>${it.ia.puntos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul></details>`;
    }
  } else if (it.resumen) {
    cuerpo = `<p class="cuerpo">${esc(it.resumen)}</p>`;
  }

  const meta = [it.org, refFecha ? refFecha.replace("con fecha ", "Fechada el ") : ""].filter(Boolean).map(esc).join(" · ");
  const enlaces = [
    `<a href="${esc(it.url)}" target="_blank" rel="noopener">${ENLACE_PRINCIPAL[it.fuente] || "Ver fuente"} ${ICONO.externo}</a>`,
    ...Object.entries(it.extra || {}).map(([nombre, url]) =>
      `<a href="${esc(url)}" target="_blank" rel="noopener" title="${esc(nombre)}">${esc(nombre.length > 32 ? nombre.slice(0, 30) + "…" : nombre)}</a>`),
  ].join("");

  return `<article class="nota t-${it.tipo}">
    <div class="nota-cab"><p class="antetitulo">${antetitulo}</p><div class="etiquetas">${etiquetas}</div></div>
    <h3><a href="${esc(it.url)}" target="_blank" rel="noopener" title="${esc(it.titulo)}">${esc(it.titular)}</a></h3>
    ${cuerpo}
    ${meta ? `<p class="meta">${meta}</p>` : ""}
    <div class="enlaces">${enlaces}</div>
  </article>`;
}

function htmlCargos(grupo) {
  const filas = grupo.map((it) => `<li>
      <a href="${esc(it.url)}" target="_blank" rel="noopener" title="${esc(it.titulo)}">${esc(it.titular)}</a>
      ${it.org ? `<span>${esc(it.org)}</span>` : ""}
    </li>`).join("");
  return `<details class="grupo t-nombramientos">
    <summary>
      <span class="antetitulo"><i class="dot"></i>Nombramientos y ceses</span>
      <span class="grupo-n">${plural(grupo.length, "publicación", "publicaciones")}</span>
    </summary>
    <ul class="lista-cargos">${filas}</ul>
  </details>`;
}

function pintar() {
  const feed = $("#feed");
  if (!filtrados.length) {
    feed.innerHTML = `<div class="vacio">${ICONO.vacio}<p><strong>Nada por aquí</strong></p><p>No hay publicaciones con estos filtros. Prueba a ampliar el periodo.</p></div>`;
    return;
  }
  let html = "", restantes = estado.mostrados, pendientes = 0;
  for (const dia of bloques()) {
    if (restantes <= 0) { pendientes += dia.bloques.length; continue; }
    const visibles = dia.bloques.slice(0, restantes);
    pendientes += dia.bloques.length - visibles.length;
    restantes -= visibles.length;
    const titulo = fechaTitulo(dia.fecha);
    const sub = (titulo === "Hoy" || titulo === "Ayer" ? fechaLarga(dia.fecha) + " · " : "")
      + plural(dia.total, "publicación", "publicaciones");
    html += `<section class="dia">
      <header class="dia-cab"><h2>${titulo}</h2><p>${sub}</p></header>
      ${htmlEsencial(dia.fecha)}
      ${visibles.map((b) => (b.item ? htmlNota(b.item) : htmlCargos(b.grupo))).join("")}
    </section>`;
  }
  if (pendientes > 0) html += `<button class="mas" type="button" id="mas">Cargar más</button>`;
  feed.innerHTML = html;
  $("#mas")?.addEventListener("click", () => { estado.mostrados += PAGINA; pintar(); });
}

function actualizar() {
  estado.mostrados = PAGINA;
  escribirURL();
  filtrar();
  pintar();
}

// ---------- pestañas (Noticias / Guía), con el hash de la URL ----------

function mostrarVista() {
  const vista = location.hash === "#guia" ? "guia" : "feed";
  $("#feed").hidden = vista !== "feed";
  $("#vista-guia").hidden = vista !== "guia";
  document.body.classList.toggle("vista-guia", vista === "guia");
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("activa", t.dataset.vista === vista));
  scrollTo(0, 0);
}
addEventListener("hashchange", mostrarVista);

// ---------- arranque ----------

async function iniciar() {
  mostrarVista();
  leerURL();
  sincronizarFormulario();
  const f = $("#filtros");
  f.addEventListener("change", (e) => {
    if (e.target.name === "q") return;
    estado.tipo = f.tipo.value;
    estado.dias = Number(f.dias.value);
    actualizar();
  });
  $("#orden").addEventListener("click", () => {
    estado.orden = estado.orden === "recientes" ? "antiguas" : "recientes";
    sincronizarFormulario();
    actualizar();
  });
  let espera;
  f.q.addEventListener("input", () => {
    clearTimeout(espera);
    espera = setTimeout(() => { estado.q = f.q.value.trim(); actualizar(); }, 250);
  });

  try {
    const r = await fetch("noticias.json", { cache: "no-cache" });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    datos = await r.json();
    $("#estado-texto").textContent = `Actualizado ${hace(datos.generado)}`;
    $("#estado").title = `Generado: ${new Date(datos.generado).toLocaleString("es-ES")}`;
  } catch (e) {
    $("#estado").classList.add("ko");
    $("#estado-texto").textContent = "No se pudieron cargar las noticias";
    console.error(e);
  }
  filtrar();
  pintar();
}

iniciar();

if ("serviceWorker" in navigator) {
  addEventListener("load", () => navigator.serviceWorker.register("sw.js").catch(() => {}));
}
