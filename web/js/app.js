import { $, h, api, flujo, aviso, confirmar, errorEnFormulario, limpiarFormulario, sinMovimiento } from "./util.js";
import { TEMAS as ORDEN, crearFigura } from "./figura.js";
import { Voz, Oido } from "./voz.js";
import * as gente from "./gente.js";

const NOMBRES = { caracter: "Tu carácter", gustos: "Tus gustos", raices: "Tus raíces", gente: "Tu gente", trabajo: "Tu trabajo", dia: "Tu día a día", ideas: "Tus ideas", suenos: "Tus sueños" };
const IDEAS = { raices: "¿De dónde eres?", gustos: "¿Qué música escuchas?", trabajo: "¿A qué te dedicas?", caracter: "¿Cómo eres?", gente: "¿A quién llamas cuando pasa algo?", dia: "¿Cómo es un día normal?", ideas: "¿Qué es importante para ti?", suenos: "¿Cómo te ves en el futuro?" };
const NADA = new Proxy({ donde: () => null }, { get: (o, k) => o[k] ?? (() => {}) });
let figura = NADA, yo = null, toca = null, niveles = {}, oido = null, enviando = false, hablando = false, demo = null;
const cuerpo = document.body, respuesta = $("#respuesta"), mensaje = $("#mensaje"), hilo = $("#hilo");
const voz = new Voz({ alNivel: (n) => figura.boca(n) });
const raton = matchMedia("(hover: hover)").matches;

// ───────────── vistas ─────────────
function vista(v) {
  cuerpo.dataset.vista = v;
  for (const x of ["acceso", "entrevista", "hablar", "gente"]) $(`#v-${x}`).hidden = x !== v;
  $("#barra").hidden = v === "acceso";
  for (const b of document.querySelectorAll("[data-ir]")) b.toggleAttribute("aria-current", b.dataset.ir === v);
  scrollTo(0, 0);
}
async function ir(v) {
  if (v === cuerpo.dataset.vista) return;
  oido?.parar?.(); voz.callar();
  vista(v);
  try {
    if (v === "entrevista") poner(await api("GET", "/api/entrevista"));
    if (v === "hablar") await abrirCharla();
    if (v === "gente") await gente.cargar((t) => voz.decir("gemela", t));
  } catch (e) { aviso(e.message); }
}
$("#vistas").addEventListener("click", (e) => { const b = e.target.closest("[data-ir]"); if (b) { voz.preparar(); ir(b.dataset.ir); } });
$("#marca").addEventListener("click", (e) => { e.preventDefault(); if (yo) ir("entrevista"); });

/** Lo que se sabe: la figura, los temas y el porcentaje. */
function saber(d) {
  niveles = d.niveles;
  figura.niveles(niveles);
  $("#total").textContent = `${d.total} %`;
  for (const b of $("#temas").children) {
    const n = niveles[b.dataset.tema];
    b.style.setProperty("--n", n ? Math.sqrt(n) : 0);
    b.setAttribute("aria-label", `${NOMBRES[b.dataset.tema]}, ${Math.round(n * 100)} %`);
  }
}
/** Tras acceder, la figura deja de enseñar cómo quedaría y pasa a ser la de esta persona. */
function demostrar(si) {
  clearInterval(demo); demo = null;
  if (!si) return;
  const lleno = (n) => Object.fromEntries(ORDEN.map((t) => [t, n]));
  if (sinMovimiento()) return figura.niveles(lleno(1));
  const orden = ["trabajo", "raices", "dia", "gente", "gustos", "caracter", "ideas", "suenos"];
  let i = 0;
  const paso = () => {
    const k = i++ % 26;
    figura.niveles(k > 23 ? lleno(0) : Object.fromEntries(orden.map((t, j) => [t, Math.max(0, Math.min(1, (k + 1 - j) / 2))])));
  };
  paso(); demo = setInterval(paso, 750);
}

// ───────────── entrevista ─────────────
$("#temas").append(...ORDEN.map((t) => h("button", { type: "button", "aria-pressed": "false", dataset: { tema: t }, style: { "--c": `var(--${t})` },
  onclick: (e) => otra(e.currentTarget.getAttribute("aria-pressed") === "true" ? "" : t), onpointerenter: () => figura.foco(t), onpointerleave: () => figura.foco(toca?.tema), onfocus: () => figura.foco(t) }, h("i"), NOMBRES[t])));

function poner(d, { leer = false, animar = false } = {}) {
  toca = d;
  if (d.niveles) saber(d);
  if ("elegido" in d) for (const b of $("#temas").children) b.setAttribute("aria-pressed", String(b.dataset.tema === d.elegido));
  const caja = $("#caja-pregunta");
  $("#v-entrevista").style.setProperty("--tema", `var(--${d.tema})`);
  figura.foco(d.tema);
  $("#de-tema").textContent = d.origen === "pendiente" ? "Alguien se lo preguntó a tu gemela y no lo sabía" : NOMBRES[d.tema];
  $("#pregunta").textContent = d.pregunta;
  caja.classList.remove("sale", "piensa", "entra");
  if (animar) { void caja.offsetWidth; caja.classList.add("entra"); }
  if (leer) voz.decir("entrevista", d.pregunta);
}
function crecer(t) { t.style.height = "auto"; t.style.height = `${t.scrollHeight}px`; }
respuesta.addEventListener("input", () => crecer(respuesta));
mensaje.addEventListener("input", () => crecer(mensaje));

/** Las palabras salen de lo escrito y van a parar a la zona de la figura que les toca. */
function volar(texto, desde, tema) {
  const a = figura.donde(tema);
  if (!a || sinMovimiento()) return;
  const palabras = texto.split(/\s+/).filter((p) => p.length > 2).slice(0, 18);
  palabras.forEach((p, i) => {
    const el = h("span.palabra", { "aria-hidden": "true" }, p);
    cuerpo.append(el);
    const x0 = desde.left + 22 + (i % 6) / 6 * (desde.width - 100), y0 = desde.top + 24 + Math.floor(i / 6) * 26;
    const x1 = a.x + (Math.random() - .5) * 60, y1 = a.y + (Math.random() - .5) * 40;
    el.animate([
      { transform: `translate(${x0}px, ${y0}px)`, opacity: 1, color: "var(--tinta)" },
      { transform: `translate(${(x0 * .45 + x1 * .55)}px, ${Math.min(y0, y1) - 40 - Math.random() * 70}px) scale(.8)`, opacity: 1, color: `var(--${tema})`, offset: .6 },
      { transform: `translate(${x1}px, ${y1}px) scale(.12)`, opacity: .5, color: `var(--${tema})` },
    ], { duration: 950 + Math.random() * 350, delay: i * 38, easing: "cubic-bezier(.45,.05,.4,1)", fill: "both" }).finished.then(() => el.remove());
  });
  setTimeout(() => figura.pulso(tema), 1150);
}

async function contestar() {
  const t = respuesta.value.trim();
  if (!t || enviando || !toca) return;
  enviando = true;
  voz.callar(); voz.preparar();
  const sitio = respuesta.getBoundingClientRect(), tema = toca.tema, caja = $("#caja-pregunta"), boton = $("#form-respuesta [type=submit]");
  boton.disabled = true;
  let pensar = null;
  try {
    let fin = null, guardada = false;
    const apuntar = (e) => { if (guardada) return; guardada = true; respuesta.value = ""; crecer(respuesta); volar(t, sitio, tema); setTimeout(() => saber(e), sinMovimiento() ? 0 : 900); };
    await flujo("/api/entrevista/responder", { n: toca.n, texto: t }, (e) => {
      if (e.tipo === "guardada") {
        apuntar(e);
        caja.classList.add("sale");
        pensar = setTimeout(() => { caja.classList.remove("sale"); caja.classList.add("piensa", "entra"); $("#pregunta").textContent = "Mmm, a ver…"; }, 260);
      } else if (e.tipo === "error") throw new Error(e.error);
      else if (e.tipo === "fin") fin = e;
    });
    clearTimeout(pensar);
    if (!fin) throw new Error("Se ha cortado la conexión. Recarga la página para seguir.");
    if (fin.guardada) {
      const directa = !guardada;
      apuntar(fin);
      if (directa && !sinMovimiento()) { caja.classList.add("sale"); await new Promise((ok) => setTimeout(ok, 1000)); }   // que lleguen las palabras
    } else { respuesta.value = ""; crecer(respuesta); }
    const { niveles: _n, ...sig } = fin;
    poner(sig, { leer: true, animar: true });
    $("#anuncio").textContent = fin.pregunta;
  } catch (e) {
    clearTimeout(pensar);
    caja.classList.remove("sale");
    aviso(e.message);
    if (!respuesta.value) api("GET", "/api/entrevista").then((d) => poner(d)).catch(() => {});
  }
  enviando = false;
  boton.disabled = false;
  if (raton) respuesta.focus({ preventScroll: true });
}
async function otra(tema) {
  if (enviando) return;
  enviando = true;
  voz.preparar();
  try { poner(await api("POST", "/api/entrevista/otra", tema === undefined ? {} : { tema }), { leer: true, animar: true }); } catch (e) { aviso(e.message); }
  enviando = false;
}
$("#form-respuesta").addEventListener("submit", (e) => { e.preventDefault(); contestar(); });
$("#otra").addEventListener("click", () => otra());
for (const [campo, enviar] of [[respuesta, contestar], [mensaje, () => preguntar(mensaje.value)]])
  campo.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); enviar(); } });

// ───────────── micrófono ─────────────
for (const boton of document.querySelectorAll(".micro")) {
  boton.hidden = !Oido.posible;
  const campo = boton.closest("form").querySelector("textarea"), invita = campo.placeholder;
  boton.addEventListener("click", async () => {
    if (oido) return oido.parar?.();
    voz.callar(); voz.preparar();
    oido = new Oido();
    boton.setAttribute("aria-pressed", "true");
    campo.placeholder = "Te escucho…";
    const entrevista = campo === respuesta;
    try {
      const t = await oido.escuchar((n) => boton.style.setProperty("--nivel", n), entrevista ? 2600 : 1500);
      if (!t) aviso("No he oído nada. Prueba más cerca del micrófono.");
      else if (entrevista) { campo.value = `${campo.value.trim()} ${t}`.trim(); crecer(campo); campo.focus(); }     // se repasa antes de guardarlo
      else preguntar(t);
    } catch (e) { aviso(e.message); }
    oido = null;
    boton.setAttribute("aria-pressed", "false");
    campo.placeholder = invita;
  });
}

// ───────────── hablar con ella ─────────────
const abajo = () => { hilo.scrollTop = hilo.scrollHeight; };
function pintarMio(t) { hilo.append(h("div.mio", null, t)); }
function pintarSuyo(m) {
  const dicho = h("p.dicho", null, m.texto), pie = h("div.bajo-dicho"), el = h("div.suyo", null, dicho, pie);
  const fuentes = m.extra.fuentes || [];
  if (m.extra.corregida) pie.append(h("span", null, "Corregido por ti"));
  else {
    if (fuentes.length) pie.append(h("span", { title: fuentes.map((f) => f.pregunta).join("\n") }, h("i.punto", { style: { "--tema": `var(--${fuentes[0].tema})` } }), `Sale de «${NOMBRES[fuentes[0].tema]}»`));
    if (m.id && (fuentes.length || m.extra.nolose)) pie.append(h("button.enlace", { type: "button", onclick: (e) => corregir(el, m, e.currentTarget) }, m.extra.nolose ? "Contárselo ahora" : "Yo no diría eso"));
  }
  return el;
}
function corregir(el, m, boton) {
  boton.hidden = true;
  const campo = h("textarea", { maxlength: "3000", "aria-label": "Qué habrías dicho tú", placeholder: "¿Qué habrías dicho tú?" });
  const form = h("form.corregir", { onsubmit: async (e) => {
    e.preventDefault();
    if (!campo.value.trim()) return campo.focus();
    try {
      const sitio = campo.getBoundingClientRect(), t = campo.value;
      const r = await api("POST", "/api/charla/corregir", { mensaje: m.id, texto: t });
      volar(t, sitio, r.tema); saber(r);
      el.replaceWith(pintarSuyo({ ...m, texto: r.texto, extra: { corregida: true } }));
    } catch (err) { aviso(err.message); }
  } }, campo, h("div", null, h("button.boton", { type: "submit" }, "Que lo aprenda"), h("button.enlace", { type: "button", onclick: () => { form.remove(); boton.hidden = false; } }, "Cancelar")));
  el.append(form);
  campo.focus();
  form.scrollIntoView({ block: "nearest" });
}
function ideas() {
  const sabidas = ORDEN.filter((t) => niveles[t] > 0);
  $("#ideas").replaceChildren(...sabidas.slice(0, 3).map((t) => h("button", { type: "button", onclick: () => preguntar(IDEAS[t]) }, IDEAS[t])));
  $("#ideas").hidden = !!hilo.querySelector(".mio");
}
async function abrirCharla() {
  const { mensajes } = await api("GET", "/api/charla");
  hilo.replaceChildren();
  if (!mensajes.length) {
    const vacia = !Object.values(niveles).some((n) => n > 0);
    hilo.append(h("div.vacio-hilo", null, h("h1", null, vacia ? "Todavía no sabe nada de ti" : "Pregúntale algo de ti"),
      h("p.entrada", { style: { margin: "0" } }, vacia ? "Contesta unas cuantas preguntas y vuelve: hablará con lo que le hayas contado." : "Contesta con tus palabras. Si no sabe algo, lo dice, y el entrevistador te lo preguntará."),
      vacia ? h("button.boton", { type: "button", onclick: () => ir("entrevista") }, "Ir a la entrevista") : null));
  }
  for (const m of mensajes) if (m.rol === "persona") pintarMio(m.texto); else hilo.append(pintarSuyo(m));
  ideas(); abajo();
  if (raton) mensaje.focus({ preventScroll: true });
}
async function preguntar(t) {
  t = t.trim();
  if (!t || hablando) return;
  hablando = true;
  voz.callar(); voz.preparar(); voz.quien = "gemela";
  hilo.querySelector(".vacio-hilo")?.remove();
  mensaje.value = ""; crecer(mensaje);
  pintarMio(t); ideas();
  const espera = h("p.pensando", { role: "status" }, h("i"), h("i"), h("i"), h("span"));
  let el = h("div.suyo", null, espera), dicho = "", fin = null;
  hilo.append(el); abajo();
  figura.pensar(true);
  try {
    await flujo("/api/charla", { texto: t }, (e) => {
      if (e.tipo === "cola") espera.lastChild.textContent = "Está con otra persona, enseguida te contesta";
      else if (e.tipo === "texto") {
        figura.pensar(false);
        dicho += e.texto;
        el.replaceChildren(h("p.dicho", null, dicho)); abajo();
        voz.oirTexto(`${e.texto} `);
      } else if (e.tipo === "error") throw new Error(e.error);
      else if (e.tipo === "fin") fin = e;
    });
    voz.terminar();
    if (!dicho) throw new Error("Se ha cortado la conexión. Vuelve a preguntárselo.");
    const nuevo = pintarSuyo({ id: fin?.id, texto: dicho, extra: fin || {} });
    el.replaceWith(nuevo);
    if (fin?.fuentes?.[0]) figura.pulso(fin.fuentes[0].tema);
    $("#anuncio").textContent = dicho;
  } catch (e) {
    voz.callar();
    el.replaceChildren(h("p.fallo", { role: "alert" }, e.message));
  }
  figura.pensar(false);
  hablando = false;
  abajo();
}

// ───────────── lo que sabe ─────────────
$("#abrir-sabe").addEventListener("click", async () => {
  try { pintarSabe(await api("GET", "/api/sabe")); $("#hoja-sabe").showModal(); } catch (e) { aviso(e.message); }
});
function pintarSabe(d) {
  saber(d);
  const f = d.forma, caja = $("#sabe-cuerpo");
  caja.replaceChildren(
    d.respuestas.length ? h("div", null, h("h3", null, "Cómo hablas"), h("p.nota", null, !f.rasgos.length ? "Con unas respuestas más empezará a cogerte el tono."
      : `${f.palabras} palabras tuyas: ${f.rasgos.join(", ")}.${f.expresiones.length ? ` Repites ${f.expresiones.map((e) => `«${e}»`).join(", ")}.` : ""}`)) : h("p", null, "Todavía nada. Lo que contestes en la entrevista aparecerá aquí, y podrás cambiarlo o borrarlo."),
    d.pendientes.length ? h("div", null, h("h3", null, "Lo que no supo contestar"), h("p.nota", null, d.pendientes.join(" · "))) : "",
    ...ORDEN.filter((t) => d.respuestas.some((r) => r.tema === t)).map((t) => h("section.sabe-tema", null,
      h("h3", null, h("i.punto", { style: { "--tema": `var(--${t})` } }), NOMBRES[t], h("small", null, `${Math.round(d.niveles[t] * 100)} %`)),
      ...d.respuestas.filter((r) => r.tema === t).map(dato))),
    d.respuestas.length ? h("button.enlace", { type: "button", style: { "justify-self": "start" }, onclick: async () => {
      if (!await confirmar({ titulo: "¿Vaciar la charla?", texto: "Se borra lo que has hablado con tu gemela. Lo que sabe de ti se queda.", boton: "Vaciar" })) return;
      try { await api("DELETE", "/api/charla", {}); if (cuerpo.dataset.vista === "hablar") await abrirCharla(); aviso("Charla vaciada."); } catch (e) { aviso(e.message); }
    } }, "Vaciar la charla con tu gemela") : "");
}
function dato(r) {
  const texto = h("p", null, r.respuesta);
  const botones = h("div", null, h("button.enlace", { type: "button", onclick: () => editar() }, "Cambiar"), h("button.enlace", { type: "button", onclick: async () => {
    if (!await confirmar({ titulo: "¿Que lo olvide?", texto: `Tu gemela dejará de saber lo que contestaste a «${r.pregunta}»`, boton: "Olvidar" })) return;
    try { await api("DELETE", `/api/respuestas/${r.id}`, {}); pintarSabe(await api("GET", "/api/sabe")); } catch (e) { aviso(e.message); }
  } }, "Olvidar"));
  const el = h("div.dato", null, h("small", null, r.pregunta), texto, botones);
  function editar() {
    const campo = h("textarea", { maxlength: "3000", "aria-label": "Tu respuesta" });
    campo.value = r.respuesta;
    const form = h("form", { onsubmit: async (e) => {
      e.preventDefault();
      try { const d = await api("PUT", `/api/respuestas/${r.id}`, { respuesta: campo.value }); saber(d); el.replaceWith(dato(d.respuesta)); } catch (err) { aviso(err.message); }
    } }, campo, h("button.boton.suave", { type: "submit" }, "Guardar"));
    texto.replaceWith(form); botones.remove(); campo.focus();
  }
  return el;
}

// ───────────── voz y hojas ─────────────
function pintarVoz() { $("#voz").setAttribute("aria-pressed", String(voz.activa)); $("#voz").title = voz.activa ? "Quitar la voz" : "Poner la voz"; }
$("#voz").addEventListener("click", () => { voz.poner(!voz.activa); pintarVoz(); voz.preparar(); if (voz.activa && cuerpo.dataset.vista === "entrevista" && toca) voz.decir("entrevista", toca.pregunta); });
pintarVoz();
for (const r of document.querySelectorAll("[name=cual-voz]")) {
  r.checked = r.value === voz.cual;
  r.addEventListener("click", () => { voz.elegir(r.value); voz.poner(true); pintarVoz(); voz.preparar(); voz.decir("gemela", `Hola, soy ${yo.nombre.split(" ")[0]}, o casi.`); });
}
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-cerrar]")) e.target.closest("dialog").close();
  else if (e.target instanceof HTMLDialogElement && e.target.id !== "modal-rescate") e.target.close();
});
$("#modal-rescate").addEventListener("cancel", (e) => { if (!$("#rescate-guardada").checked) e.preventDefault(); });

// ───────────── cuenta ─────────────
const formularios = ["entrar", "registro", "recuperar"];
function mostrarForm(cual) { for (const f of formularios) $(`#form-${f}`).hidden = f !== cual; limpiarFormulario($(`#form-${cual}`)); }
document.querySelectorAll("[data-form]").forEach((b) => b.addEventListener("click", () => mostrarForm(b.dataset.form)));
for (const f of formularios) $(`#form-${f}`).addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.target, boton = form.querySelector("[type=submit]");
  limpiarFormulario(form);
  boton.disabled = true;
  voz.preparar();
  try {
    const r = await api("POST", `/api/${f}`, Object.fromEntries(new FormData(form)));
    form.reset();
    if (r.rescate) await ensenarRescate(r.rescate);
    await entrar(true);
  } catch (err) { errorEnFormulario(form, err); }
  boton.disabled = false;
});
function ensenarRescate(clave) {
  const d = $("#modal-rescate");
  $("#clave-rescate").textContent = clave;
  $("#rescate-guardada").checked = false;
  $("#rescate-listo").disabled = true;
  d.showModal();
  return new Promise((ok) => d.addEventListener("close", () => { $("#clave-rescate").textContent = ""; ok(); }, { once: true }));
}
$("#rescate-guardada").addEventListener("change", (e) => { $("#rescate-listo").disabled = !e.target.checked; });
$("#rescate-listo").addEventListener("click", () => { voz.preparar(); $("#modal-rescate").close(); });
$("#copiar-rescate").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("#clave-rescate").textContent); aviso("Copiada"); } catch { aviso("No se ha podido copiar: selecciónala a mano."); }
});
$("#abrir-cuenta").addEventListener("click", () => { $("#cuenta-correo").textContent = yo.correo; $("#form-nombre").elements.nombre.value = yo.nombre; $("#hoja-cuenta").showModal(); });
$("#form-nombre").addEventListener("submit", async (e) => {
  e.preventDefault();
  const nombre = e.target.elements.nombre.value.trim();
  try { await api("PUT", "/api/yo", { nombre }); yo.nombre = nombre; limpiarFormulario(e.target); aviso("Nombre guardado."); } catch (err) { errorEnFormulario(e.target, err); }
});
$("#form-clave").addEventListener("submit", async (e) => {
  e.preventDefault();
  try { await api("PUT", "/api/yo", Object.fromEntries(new FormData(e.target))); e.target.reset(); limpiarFormulario(e.target); aviso("Contraseña cambiada."); } catch (err) { errorEnFormulario(e.target, err); }
});
$("#form-baja").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!await confirmar({ titulo: "¿Borrar tu cuenta?", texto: "Se borran tu gemela, tus charlas y las caras de tu gente. No se puede deshacer.", boton: "Borrar todo" })) return;
  try { await api("DELETE", "/api/yo", Object.fromEntries(new FormData(e.target))); e.target.reset(); fuera(); } catch (err) { errorEnFormulario(e.target, err); }
});
$("#salir").addEventListener("click", async () => { try { await api("POST", "/api/salir", {}); fuera(); } catch (e) { aviso(e.message); } });
function fuera() {
  yo = toca = null; niveles = {}; voz.callar(); oido?.parar?.();
  hilo.replaceChildren(); $("#sabe-cuerpo").replaceChildren(); $("#pregunta").textContent = ""; respuesta.value = mensaje.value = ""; gente.vaciar();
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
  figura.foco(null); vista("acceso"); mostrarForm("entrar"); demostrar(true);
}
document.addEventListener("gemela:sesion-perdida", () => { if (yo) { fuera(); aviso("Tu sesión ha caducado. Entra otra vez."); } });

// ───────────── arranque ─────────────
async function entrar(leer = false) {
  yo = (await api("GET", "/api/yo")).usuario;
  if (!yo) { vista("acceso"); demostrar(true); return; }
  demostrar(false);
  vista("entrevista");
  poner(await api("GET", "/api/entrevista"), { leer, animar: true });
  if (raton) respuesta.focus({ preventScroll: true });
  api("POST", "/api/precalentar", {}).catch(() => {});
}
crearFigura($("#lienzo"), $("#hueco")).then((f) => { if (f) figura = f; }).catch(() => {}).finally(() => {
  entrar().catch((e) => { vista("acceso"); aviso(e.message); }).finally(() => cuerpo.classList.add("lista"));
});
