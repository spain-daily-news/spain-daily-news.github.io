// Pinta el feed a partir de noticias.json: filtros, búsqueda, orden, agrupación por día
// y "cargar más". Todo en el navegador; la web es estática (GitHub Pages).
"use strict";

const PAGINA = 30;
const TIPOS = { normas: "Normas", nombramientos: "Nombramientos", consejo: "Consejo de Ministros", parlamento: "Parlamento" };
const ORDEN_TIPO = { consejo: 0, parlamento: 1, normas: 2, nombramientos: 3 };
const DIAS = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];
const MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre"];
const ICONO = {
  externo: '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path fill="currentColor" d="M14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7ZM19 19H5V5h7V3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7h-2v7Z"/></svg>',
  pdf: '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path fill="currentColor" d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6Zm4 18H6V4h7v5h5v11ZM8 12h8v2H8v-2Zm0 4h8v2H8v-2Z"/></svg>',
  enlace: '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path fill="currentColor" d="M3.9 12a3.1 3.1 0 0 1 3.1-3.1h4V7H7a5 5 0 0 0 0 10h4v-1.9H7A3.1 3.1 0 0 1 3.9 12ZM8 13h8v-2H8v2Zm9-6h-4v1.9h4a3.1 3.1 0 0 1 0 6.2h-4V17h4a5 5 0 0 0 0-10Z"/></svg>',
  vacio: '<svg viewBox="0 0 24 24" width="48" height="48" aria-hidden="true"><path fill="currentColor" d="M20 3H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2Zm0 16H4V5h16v14ZM6 7h12v3H6V7Zm0 5h5v2H6v-2Zm0 3h5v2H6v-2Zm7-3h5v5h-5v-5Z"/></svg>',
};

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const normalizar = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

// "Hoy" según la hora de Madrid, como YYYY-MM-DD
const hoyMadrid = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" }).format(new Date());
const restarDias = (iso, n) => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - n); return d.toISOString().slice(0, 10); };

function fechaHumana(iso) {
  const hoy = hoyMadrid();
  if (iso === hoy) return "Hoy";
  if (iso === restarDias(hoy, 1)) return "Ayer";
  const d = new Date(iso + "T12:00:00Z");
  let t = `${DIAS[d.getUTCDay()]} ${d.getUTCDate()} de ${MESES[d.getUTCMonth()]}`;
  if (iso.slice(0, 4) !== hoy.slice(0, 4)) t += ` de ${iso.slice(0, 4)}`;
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
  history.replaceState(null, "", qs ? `?${qs}` : location.pathname);
}

function sincronizarFormulario() {
  const f = $("#filtros");
  f.q.value = estado.q;
  f.querySelector(`input[name=tipo][value="${estado.tipo}"]`).checked = true;
  f.querySelector(`input[name=dias][value="${estado.dias}"]`).checked = true;
  f.orden.value = estado.orden;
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
    || ORDEN_TIPO[a.tipo] - ORDEN_TIPO[b.tipo] || (a.id < b.id ? -1 : 1));
}

// ---------- pintado ----------

function htmlResumenDia(fecha) {
  const rd = datos.dias[fecha];
  if (!rd || estado.q) return "";
  const MAX_CITAS = 3;
  const puntos = rd.puntos.map((p) => {
    const citas = p.fuentes.slice(0, MAX_CITAS).map((f) =>
      `<a class="cita" href="${esc(f.url)}" target="_blank" rel="noopener" title="${esc(f.titulo)}">${esc(f.fuente)}</a>`).join("");
    const resto = p.fuentes.length - MAX_CITAS;
    const mas = resto > 0
      ? `<span class="cita" title="${esc(p.fuentes.slice(MAX_CITAS).map((f) => f.titulo).join("\n"))}">+${resto}</span>` : "";
    return `<li>${esc(p.texto)}${citas}${mas}</li>`;
  }).join("");
  return `<section class="resumen-dia" aria-label="Resumen del día">
    <p class="ia-etiqueta">✦ Resumen del día</p>
    <h3>${esc(rd.titular)}</h3>
    <ul>${puntos}</ul>
    <p class="ia-nota">Generado con IA a partir de las publicaciones oficiales del día. Comprueba los detalles en las fuentes enlazadas.</p>
  </section>`;
}

function htmlTarjeta(it) {
  const extra = Object.entries(it.extra || {}).map(([nombre, url]) =>
    `<a class="btn" href="${esc(url)}" target="_blank" rel="noopener" title="${esc(nombre)}">${nombre === "PDF" || url.endsWith(".pdf") ? ICONO.pdf : ICONO.enlace}<span>${esc(nombre)}</span></a>`).join("");
  let cuerpo = "";
  if (it.ia) {
    const puntos = it.ia.puntos.length ? `<ul>${it.ia.puntos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>` : "";
    cuerpo = `<div class="ia"><p class="ia-etiqueta">✦ Resumen IA</p><p>${esc(it.ia.resumen)}</p>${puntos}</div>`;
  } else if (it.resumen) {
    cuerpo = `<p class="resumen">${esc(it.resumen)}</p>`;
  }
  return `<article class="card t-${it.tipo}">
    <div class="meta">
      <span class="tag tag-tipo"><i class="dot"></i>${TIPOS[it.tipo]}</span>
      <span class="tag tag-nivel n${it.nivel}">${it.nivel === 1 ? "✓ " : ""}${esc(datos.niveles[it.nivel] || "")}</span>
      ${it.ia?.relevancia === "alta" ? '<span class="tag tag-destacado">★ Destacado</span>' : ""}
    </div>
    <h3><a href="${esc(it.url)}" target="_blank" rel="noopener" title="${esc(it.titulo)}">${esc(it.titular)}</a></h3>
    ${it.ref ? `<p class="ref">${esc(it.ref)}</p>` : ""}
    ${it.org ? `<p class="org">${esc(it.org)}</p>` : ""}
    ${cuerpo}
    <div class="acciones">
      <a class="btn btn-primario" href="${esc(it.url)}" target="_blank" rel="noopener">${{ boe: "Leer en el BOE", senado: "Ver tramitación" }[it.fuente] || "Ver resumen oficial"} ${ICONO.externo}</a>
      ${extra}
    </div>
  </article>`;
}

function pintar() {
  const feed = $("#feed");
  if (!filtrados.length) {
    feed.innerHTML = `<div class="vacio">${ICONO.vacio}<p><strong>Nada por aquí</strong></p><p>No hay cambios con estos filtros. Prueba a ampliar el periodo.</p></div>`;
    return;
  }
  let html = "", ultima = "";
  for (const it of filtrados.slice(0, estado.mostrados)) {
    if (it.fecha !== ultima) {
      html += `<h2 class="dia">${fechaHumana(it.fecha)}</h2>${htmlResumenDia(it.fecha)}`;
      ultima = it.fecha;
    }
    html += htmlTarjeta(it);
  }
  if (filtrados.length > estado.mostrados) {
    html += `<button class="btn mas" type="button" id="mas">Cargar más (${filtrados.length - estado.mostrados})</button>`;
  }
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
    estado.orden = f.orden.value;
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
