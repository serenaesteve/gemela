// «Tu gente»: el catálogo de caras, su entrenamiento y la pregunta «¿quién es?».
import { $, h, api, flujo, subir, aviso, confirmar, errorEnFormulario, limpiarFormulario, sinMovimiento } from "./util.js";

let datos = null, alDecir = () => {}, trabajando = false;

export async function cargar(decir) { alDecir = decir; pintar(await api("GET", "/api/personas")); }
export function vaciar() { datos = null; $("#personas").replaceChildren(); $("#vista-foto").hidden = $("#curva").hidden = true; $("#marco").replaceChildren(); $("#dice").textContent = ""; }

/** La foto sale ya reducida del navegador: pesa menos y llega derecha. */
async function reducir(archivo) {
  try {
    const mapa = await createImageBitmap(archivo, { imageOrientation: "from-image" });
    const k = Math.min(1, 1400 / Math.max(mapa.width, mapa.height));
    const c = h("canvas"); c.width = Math.round(mapa.width * k); c.height = Math.round(mapa.height * k);
    c.getContext("2d").drawImage(mapa, 0, 0, c.width, c.height);
    mapa.close();
    return await new Promise((ok, no) => c.toBlob((b) => (b ? ok(b) : no()), "image/jpeg", .92));
  } catch { return archivo; }
}

function pintar(d) {
  datos = d;
  const { personas, modelo, min_fotos: min, listas } = d;
  $("#gente-entrada").textContent = personas.length
    ? `Con ${min} fotos por persona ya puede aprender; con 8 o 10 distintas acierta mucho más.`
    : `Añade a dos personas o más, con ${min} fotos de cada una. Tu gemela aprenderá a distinguirlas y te dirá quién sale en una foto nueva.`;
  $("#personas").replaceChildren(...personas.map((p) => {
    const faltan = min - p.fotos.length;
    const campo = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", multiple: true, "aria-label": `Añadir fotos de ${p.nombre}` });
    campo.addEventListener("change", () => anadir(p, [...campo.files], estado));
    const estado = h("small", { role: "status" }, faltan > 0 ? `Faltan ${faltan} foto${faltan > 1 ? "s" : ""}` : `${p.fotos.length} fotos`);
    return h("li", null, h("h3", null, p.nombre, p.relacion ? h("span", null, p.relacion) : null),
      h("div.acciones", null, estado, h("button.enlace", { type: "button", "aria-label": `Borrar a ${p.nombre}`, onclick: () => borrar(p) }, "Borrar")),
      h("div.caras", null, ...p.fotos.map((f) => h("button.cara", { type: "button", "aria-label": `Quitar esta foto de ${p.nombre}`, onclick: () => quitar(f.id) }, h("img", { src: `data:image/jpeg;base64,${f.miniatura}`, alt: "" }))),
        h("label.mas-fotos", null, campo, p.fotos.length ? "Más fotos" : "Añadir fotos")));
  }));
  $("#entreno").hidden = !personas.length;
  $("#quien").hidden = !modelo;
  const boton = $("#entrenar");
  boton.disabled = trabajando || listas < 2 || !!modelo?.al_dia;
  boton.textContent = modelo ? "Volver a entrenar" : "Entrenar";
  const nombre = (id) => personas.find((p) => p.id === id)?.nombre;
  $("#entreno-texto").textContent = listas < 2 ? `Hacen falta dos personas con ${min} fotos cada una.`
    : !modelo ? "Todo listo para aprender estas caras."
      : `${modelo.al_dia ? "" : "Hay cambios sin aprender. La última vez: "}${modelo.aciertos} de ${modelo.prueba} aciertos con fotos apartadas que no había visto.`
        + (modelo.confusiones.length ? ` Confunde a ${[...new Set(modelo.confusiones.map(([a, b]) => `${nombre(a)} con ${nombre(b)}`))].join(", ")}: dale más fotos.` : "");
}

async function anadir(persona, archivos, estado) {
  if (!archivos.length || trabajando) return;
  trabajando = true;
  const fallos = [];
  let ultimo = null;
  for (const [i, a] of archivos.entries()) {
    estado.textContent = `Mirando ${i + 1} de ${archivos.length}…`;
    try { ultimo = await subir(`/api/personas/${persona.id}/fotos`, await reducir(a)); } catch (e) { fallos.push(e.message); }
  }
  trabajando = false;
  pintar(ultimo || datos);
  if (fallos.length) aviso(fallos.length === 1 ? fallos[0] : `${fallos.length} fotos no han servido. ${fallos[0]}`);
}
async function quitar(id) { try { pintar(await api("DELETE", `/api/caras/${id}`, {})); } catch (e) { aviso(e.message); } }
async function borrar(p) {
  if (!await confirmar({ titulo: `¿Borrar a ${p.nombre}?`, texto: "Se borran sus fotos y lo que la gemela aprendió de su cara. Tendrás que volver a entrenar.", boton: "Borrar" })) return;
  try { pintar(await api("DELETE", `/api/personas/${p.id}`, {})); } catch (e) { aviso(e.message); }
}
$("#nueva-persona").addEventListener("click", () => { $("#form-persona").reset(); limpiarFormulario($("#form-persona")); $("#hoja-persona").showModal(); });
$("#form-persona").addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = e.target;
  try {
    pintar(await api("POST", "/api/personas", { nombre: f.nombre.value, relacion: f.relacion.value, permiso: f.permiso.checked }));
    $("#hoja-persona").close();
    $("#personas").lastElementChild?.scrollIntoView({ block: "nearest" });
  } catch (err) { errorEnFormulario(f, err); }
});

// ───────────── entrenar ─────────────
$("#entrenar").addEventListener("click", async () => {
  trabajando = true;
  $("#entrenar").disabled = true;
  $("#entreno-texto").textContent = "Aprendiendo a distinguirlas…";
  const pasos = [];
  try {
    let fin = null;
    await flujo("/api/caras/entrenar", {}, (e) => { if (e.tipo === "vuelta") pasos.push(e); else if (e.tipo === "error") throw new Error(e.error); else if (e.tipo === "fin") fin = e; });
    curva(pasos);
    trabajando = false;
    pintar(fin);
  } catch (e) { trabajando = false; pintar(datos); aviso(e.message); }
});

/** Dos líneas: el error, que baja, y los aciertos con fotos que no ha visto. */
function curva(pasos) {
  const W = 560, A = 150, x = (i) => 8 + i / Math.max(1, pasos.length - 1) * (W - 130), y = (v) => A - 12 - v * (A - 30);
  const tope = Math.max(...pasos.map((p) => p.error), .001);
  const linea = (f) => pasos.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)} ${y(f(p)).toFixed(1)}`).join("");
  const fin = pasos.at(-1), caja = $("#curva");
  const ya = y(fin.acierto), ye = y(fin.error / tope);
  caja.innerHTML = `<svg viewBox="0 0 ${W} ${A + 14}" role="img" aria-label="En ${pasos.length} vueltas el error baja y los aciertos llegan al ${Math.round(fin.acierto * 100)} %">
    <path class="eje" d="M8 ${A - 12}H${W - 122}"/><path d="${linea((p) => p.error / tope)}" stroke="var(--dia)"/><path d="${linea((p) => p.acierto)}" stroke="var(--gente)"/>
    <text x="${W - 112}" y="${ya + 4}">Aciertos ${Math.round(fin.acierto * 100)} %</text><text x="${W - 112}" y="${Math.abs(ya - ye) < 16 ? ya + 20 : ye + 4}">Error</text>
    <text x="8" y="${A + 8}">Vuelta 1</text><text x="${W - 122}" y="${A + 8}" text-anchor="end">Vuelta ${pasos.length}</text></svg>`;
  caja.hidden = false;
  if (!sinMovimiento()) for (const p of caja.querySelectorAll("path:not(.eje)")) {
    const l = p.getTotalLength();
    p.style.strokeDasharray = l;
    p.animate([{ strokeDashoffset: l }, { strokeDashoffset: 0 }], { duration: 1300, easing: "ease-out" }).finished.then(() => { p.style.strokeDasharray = ""; });
  }
}

// ───────────── ¿quién es? ─────────────
async function mirar(archivo) {
  if (!archivo || trabajando) return;
  if (!/^image\/(jpeg|png|webp)$/.test(archivo.type)) return aviso("Prueba con un JPG, un PNG o un WebP.");
  trabajando = true;
  const foto = await reducir(archivo), marco = $("#marco"), img = h("img", { alt: "La foto que has elegido" });
  if (marco.dataset.url) URL.revokeObjectURL(marco.dataset.url);
  img.src = marco.dataset.url = URL.createObjectURL(foto);
  marco.replaceChildren(img);
  $("#dice").textContent = "A ver quién es…";
  $("#vista-foto").hidden = false;
  try {
    const r = await subir("/api/quien", foto);
    for (const c of r.caras) {
      const [x, y, w, a] = c.caja.map((v) => `${(v * 100).toFixed(2)}%`);
      marco.append(h(`div${c.persona ? ".si" : ""}`, { style: { left: x, top: y, width: w, height: a } }));
    }
    $("#dice").textContent = r.dice;
    alDecir(r.dice);
  } catch (e) { $("#dice").textContent = e.message; }
  trabajando = false;
}
$("#foto-quien").addEventListener("change", (e) => { mirar(e.target.files[0]); e.target.value = ""; });
const soltar = $("#soltar");
soltar.addEventListener("dragover", (e) => { e.preventDefault(); soltar.classList.add("encima"); });
soltar.addEventListener("dragleave", () => soltar.classList.remove("encima"));
soltar.addEventListener("drop", (e) => { e.preventDefault(); soltar.classList.remove("encima"); mirar(e.dataTransfer.files[0]); });
