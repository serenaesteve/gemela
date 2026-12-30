// La voz (la del entrevistador y la de la gemela) y el oído. La voz llega frase a frase; mientras suena una se pide la siguiente.
import { ErrorApi, api, aviso } from "./util.js";

let ctx = null;
const contexto = () => { ctx ??= new AudioContext(); if (ctx.state === "suspended") ctx.resume(); return ctx; };

function medidor(analizador, alNivel) {
  const datos = new Uint8Array(analizador.fftSize);
  let sigue = true;
  (function mirar() {
    if (!sigue) return;
    analizador.getByteTimeDomainData(datos);
    let s = 0;
    for (const d of datos) s += ((d - 128) / 128) ** 2;
    alNivel(Math.min(1, Math.sqrt(s / datos.length) * 4.5));
    requestAnimationFrame(mirar);
  })();
  return () => { sigue = false; alNivel(0); };
}

// Un único reproductor para todo: el navegador lo desbloquea con el primer clic y ya queda abierto.
const altavoz = new Audio();
const SILENCIO = "data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA==";

/** El volumen cada 40 ms, para que el cuerpo se mueva al compás. No necesita tarjeta de sonido. */
async function ondas(crudo) {
  const audio = await new OfflineAudioContext(1, 1, 22050).decodeAudioData(crudo);
  const datos = audio.getChannelData(0), paso = Math.round(audio.sampleRate * .04), niveles = [];
  for (let i = 0; i < datos.length; i += paso) {
    let s = 0;
    const fin = Math.min(datos.length, i + paso);
    for (let j = i; j < fin; j++) s += datos[j] ** 2;
    niveles.push(Math.min(1, Math.sqrt(s / (fin - i)) * 4.5));
  }
  return { audio, niveles };
}

export class Voz {
  constructor({ alNivel }) {
    // solo mueve la boca la gemela; el entrevistador no tiene cara
    this.alNivel = (n) => alNivel(this.quien === "gemela" ? n : 0);
    this.quien = "gemela";
    this.activa = localStorage.getItem("gemela-voz") !== "no";
    this.cual = localStorage.getItem("gemela-cual-voz") || "dora";
    this.vez = 0; this.cola = []; this.resto = ""; this.sonando = false;
  }
  /** Hay que llamarlo dentro de un clic o de una tecla: es cuando el navegador da permiso para sonar. */
  preparar() {
    if (!this.activa) return;
    contexto();
    if (this.lista) return;
    altavoz.src = SILENCIO;
    altavoz.play().then(() => { this.lista = true; }).catch(() => {});
  }
  poner(si) { this.activa = si; localStorage.setItem("gemela-voz", si ? "si" : "no"); if (!si) this.callar(); }

  /** Alguien dice una frase entera: "entrevista" o "gemela". */
  decir(quien, texto) { this.callar(); this.quien = quien; this.oirTexto(texto); this.terminar(); }

  /** Va recibiendo la respuesta según llega y lee las frases completas. */
  oirTexto(trozo) {
    if (!this.activa) return;
    this.resto += trozo;
    let m;
    while ((m = this.resto.match(/^[\s\S]{12,}?[.!?…:](?=\s)|^[^\n]{2,}\n/))) {
      this.resto = this.resto.slice(m[0].length);
      this.encolar(m[0]);
    }
  }
  terminar() { if (this.resto.trim()) this.encolar(this.resto); this.resto = ""; }
  encolar(frase) {
    const limpia = frase.replace(/[*_#`«»]/g, "").trim();
    if (!/[\p{L}\d]/u.test(limpia)) return;
    const vez = this.vez;
    const cual = this.quien === "gemela" ? this.cual : this.cual === "clara" ? "dora" : "clara";
    // de una en una: el servidor de voz lo comparten varias webs
    const anterior = this.cola.at(-1) ?? Promise.resolve();
    this.cola.push(anterior.then(async () => {
      if (vez !== this.vez) return null;
      const r = await api("POST", "/api/voz", { texto: limpia, voz: cual });
      const crudo = Uint8Array.from(atob(r.audio), (c) => c.charCodeAt(0));
      const url = URL.createObjectURL(new Blob([crudo], { type: "audio/mpeg" }));
      return { url, ...await ondas(crudo.buffer).catch(() => ({ audio: null, niveles: [] })) };
    }).catch((e) => { this.quejarse(e instanceof ErrorApi ? e.message : "No he podido preparar la voz."); return null; }));
    if (!this.sonando) this.sonar();
  }
  async sonar() {
    this.sonando = true;
    const vez = this.vez;
    while (this.cola.length && vez === this.vez) {
      const audio = await this.cola[0];
      if (vez !== this.vez) return;
      this.cola.shift();
      if (!audio) continue;
            const bien = await this.porAltavoz(audio) || (vez === this.vez && await this.porContexto(audio.audio));
      URL.revokeObjectURL(audio.url);
      this.alNivel(0);
      if (!bien && vez === this.vez) this.quejarse("El navegador no me deja sonar. Mira que la pestaña no esté silenciada.");
    }
    if (vez === this.vez) { this.sonando = false; this.alNivel(0); }
  }
  /** Suena por un reproductor normal. Devuelve false si no arranca. */
  porAltavoz({ url, niveles }) {
    return new Promise((ok) => {
      const fin = (bien) => { clearTimeout(guardia); clearInterval(compas); this.cortar = null; altavoz.onended = altavoz.onerror = null; ok(bien); };
      const compas = setInterval(() => this.alNivel(niveles[Math.floor(altavoz.currentTime / .04)] ?? 0), 33);
      // si a los 2 segundos no ha avanzado, no está sonando
      const guardia = setTimeout(() => { if (!altavoz.currentTime) { altavoz.pause(); fin(false); } }, 2000);
      this.cortar = () => { altavoz.pause(); fin(true); };
      altavoz.onended = () => fin(true);
      altavoz.onerror = () => fin(false);
      altavoz.src = url;
      altavoz.muted = false; altavoz.volume = 1;
      altavoz.play().catch(() => fin(false));
    });
  }
  /** El otro camino, por si el primero falla. */
  async porContexto(audio) {
    const c = contexto();
    await Promise.race([c.resume(), new Promise((ok) => setTimeout(ok, 500))]);
    if (!audio || c.state !== "running") return false;
    const fuente = c.createBufferSource(), an = c.createAnalyser();
    an.fftSize = 512;
    fuente.buffer = audio;
    fuente.connect(an).connect(c.destination);
    const parar = medidor(an, this.alNivel);
    await new Promise((ok) => { fuente.onended = ok; this.cortar = () => fuente.stop(); fuente.start(); });
    this.cortar = null;
    parar();
    return true;
  }
  /** Avisa una sola vez: que no se quede muda sin explicación, pero sin dar la lata. */
  quejarse(mensaje) { if (!this.quejada) { this.quejada = true; aviso(mensaje); } }
  elegir(cual) { this.cual = cual; localStorage.setItem("gemela-cual-voz", cual); }
  callar() {
    this.vez++; this.cola = []; this.resto = "";
    this.cortar?.();
    if (this.sonando) { this.sonando = false; this.alNivel(0); }
  }
}

/** Escucha hasta que te callas (o hasta que se vuelve a pulsar) y devuelve lo que has dicho. */
export class Oido {
  static posible = !!(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);
  /** `pausa`: cuánto silencio da por terminada la frase. En la entrevista se piensa más despacio. */
  async escuchar(alNivel, pausa = 1500) {
    let flujo;
    try {
      flujo = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      throw new ErrorApi(0, "No tengo permiso para usar el micrófono. Actívalo en el navegador y prueba otra vez.");
    }
    const c = contexto(), an = c.createAnalyser(), entrada = c.createMediaStreamSource(flujo);
    an.fftSize = 512; entrada.connect(an);
    const grabadora = new MediaRecorder(flujo, { audioBitsPerSecond: 48000 });
    const trozos = [];
    grabadora.ondataavailable = (e) => trozos.push(e.data);
    const inicio = performance.now();
    let hablo = false, silencio = inicio;
    this.parar = () => { if (grabadora.state !== "inactive") grabadora.stop(); };
    const dejar = medidor(an, (n) => {
      alNivel(n);
      const ya = performance.now();
      if (n > .12) { hablo = true; silencio = ya; }
      if ((hablo && ya - silencio > pausa) || (!hablo && ya - inicio > 9000) || ya - inicio > 29000) this.parar();
    });
    await new Promise((ok) => { grabadora.onstop = ok; grabadora.start(); });
    dejar(); entrada.disconnect(); flujo.getTracks().forEach((p) => p.stop());
    if (!hablo) return "";
    const r = await fetch("/api/oir", { method: "POST", credentials: "same-origin", headers: { "X-Gemela": "1" }, body: new Blob(trozos) });
    const cuerpo = await r.json().catch(() => ({}));
    if (!r.ok) throw new ErrorApi(r.status, cuerpo.error || "No te he oído bien. ¿Me lo repites?");
    return cuerpo.texto || "";
  }
}
