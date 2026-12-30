// La gemela: un busto hecho de pinceladas. Cada zona es un tema; lo que falta por saber es polvo alrededor.
import * as THREE from "/vendor/three.module.min.js";
import { sinMovimiento } from "./util.js";

export const TEMAS = ["caracter", "gustos", "raices", "gente", "trabajo", "dia", "ideas", "suenos"];
export const PIGMENTOS = ["#ee8175", "#f0b04e", "#77aa6c", "#e8759f", "#4f9fc0", "#6d82d6", "#9d86dc", "#5ab9a8"];

const VERTICE = /* glsl */`
attribute vec3 normalP; attribute float tema; attribute vec4 azar;
uniform float uNivel[8]; uniform float uPulso[8]; uniform vec3 uPigmento[8];
uniform float uT, uBoca, uTalla, uFoco;
varying vec3 vColor;
void main() {
  int k = int(tema + .5);
  float nivel = uNivel[k], pulso = uPulso[k];
  float umbral = azar.x * .92;
  float t = smoothstep(umbral, umbral + .08, nivel);
  t = t * t * (3. - 2. * t);
  bool molde = azar.y < .34;                    // una parte marca siempre la silueta, muy pálida
  vec3 p = position;
  float labios = smoothstep(.22, .05, abs(p.x)) * smoothstep(.40, .62, p.z) * smoothstep(-.80, -.56, p.y) * step(p.y, -.25);
  p.y += (p.y < -.374 ? -.085 : .012) * uBoca * labios;
  p.z -= (p.y < -.374 ? .03 : 0.) * uBoca * labios;
  p += normalP * (.012 * sin(uT * 1.3 + azar.z * 6.3) + pulso * .10 * azar.w);
  // el polvo: fuera de la figura, dando vueltas despacio
  float a = uT * (.05 + .07 * azar.w) + azar.z * 6.283;
  float lejos = .16 + .72 * azar.w * azar.w;
  vec3 polvo = position * (1. + .10 * azar.z) + normalP * lejos + .16 * vec3(cos(a), sin(a * 1.3), sin(a));
  float s = sin(t * 3.1416) * .35;
  polvo.xz = mat2(cos(s), -sin(s), sin(s), cos(s)) * polvo.xz;
  if (!molde) p = mix(polvo, p, t);
  vec4 mv = modelViewMatrix * vec4(p, 1.);
  vec3 n = normalize(normalMatrix * normalP), ojo = normalize(-mv.xyz);
  float cara = smoothstep(-.02, .22, dot(n, ojo));
  float luz = clamp(dot(n, normalize(vec3(-.5, .62, .62))), 0., 1.);
  // puntillismo: pigmento puro, con alguna pincelada del vecino, sombra violeta y luz casi blanca
  vec3 puro = azar.w > .90 ? uPigmento[(k + 3) % 8] : uPigmento[k];
  vec3 formado = mix(mix(puro, vec3(.235, .17, .42), .62), puro, smoothstep(.0, .55, luz));
  formado = mix(formado, vec3(1., .985, .96), smoothstep(.62, 1.05, luz) * (.38 + .3 * azar.z));
  vec3 escayola = mix(vec3(.66, .635, .77), vec3(.90, .89, .945), smoothstep(.05, .85, luz));
  vec3 suelto = mix(vec3(.80, .785, .87), uPigmento[k], .22);
  vColor = mix(molde ? escayola : suelto, formado, t);
  if (uFoco >= 0. && abs(uFoco - tema) < .5) vColor = mix(vColor, uPigmento[k], .55 * (1. - t));
  vColor = mix(vColor, vec3(1.), pulso * .35);
  float talla = (molde ? .023 : .013 + .004 * azar.z) * (1. - t) + (.026 + .017 * azar.z) * t;
  talla *= mix(molde ? cara : 1., cara, t) * (1. + pulso * .5);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = talla * uTalla / -mv.z;
  if (gl_PointSize < .6) gl_Position = vec4(2., 2., 2., 1.);
}`;
const FRAGMENTO = /* glsl */`
varying vec3 vColor;
void main() {
  float r = length(gl_PointCoord - .5);
  float a = 1. - smoothstep(.5 - fwidth(r), .5, r);
  if (a < .3) discard;
  gl_FragColor = vec4(vColor, a);
}`;

export async function crearFigura(lienzo, hueco) {
  const crudo = await (await fetch("/modelo/busto.bin")).arrayBuffer();
  let motor;
  try { motor = new THREE.WebGLRenderer({ canvas: lienzo, antialias: true, alpha: true, powerPreference: "low-power" }); } catch { return null; }
  motor.outputColorSpace = THREE.LinearSRGBColorSpace;      // los pigmentos ya van en sRGB
  const n = crudo.byteLength / 10, v = new DataView(crudo);
  const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), tema = new Float32Array(n), azar = new Float32Array(n * 4);
  const centros = TEMAS.map(() => new THREE.Vector3()), cuantos = TEMAS.map(() => 0);
  for (let i = 0; i < n; i++) {
    for (let j = 0; j < 3; j++) { pos[i * 3 + j] = v.getInt16(i * 10 + j * 2, true) / 8192; nor[i * 3 + j] = v.getInt8(i * 10 + 6 + j) / 127; }
    const k = tema[i] = v.getUint8(i * 10 + 9);
    for (let j = 0; j < 4; j++) azar[i * 4 + j] = Math.random();
    if (nor[i * 3 + 2] > .3) { centros[k].add(new THREE.Vector3(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2])); cuantos[k]++; }
  }
  centros.forEach((c, k) => c.divideScalar(cuantos[k] || 1));
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  geo.setAttribute("normalP", new THREE.BufferAttribute(nor, 3));
  geo.setAttribute("tema", new THREE.BufferAttribute(tema, 1));
  geo.setAttribute("azar", new THREE.BufferAttribute(azar, 4));
  const u = {
    uNivel: { value: new Float32Array(8) }, uPulso: { value: new Float32Array(8) },
    uPigmento: { value: PIGMENTOS.map((c) => { const x = parseInt(c.slice(1), 16); return new THREE.Vector3((x >> 16) / 255, ((x >> 8) & 255) / 255, (x & 255) / 255); }) },
    uT: { value: 0 }, uBoca: { value: 0 }, uTalla: { value: 1 }, uFoco: { value: -1 },
  };
  const material = new THREE.ShaderMaterial({ uniforms: u, vertexShader: VERTICE, fragmentShader: FRAGMENTO, transparent: true });
  const busto = new THREE.Points(geo, material);
  busto.frustumCulled = false;
  const escena = new THREE.Scene(), camara = new THREE.PerspectiveCamera(24, 1, .1, 60);
  camara.position.z = 12;
  escena.add(busto);

  const quieta = sinMovimiento();
  const meta = new Float32Array(8);
  let nivel = 0, boca = 0, mx = 0, my = 0, giro = 0, cabeceo = 0, pensando = false, sucio = 4;
  const sitio = { x: 0, y: 0, s: 1, listo: false };

  function medir() {
    const w = innerWidth, a = innerHeight;
    if (lienzo.width !== Math.round(w * motor.getPixelRatio()) || camara.aspect !== w / a) {
      motor.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
      motor.setSize(w, a, false);
      camara.aspect = w / a; camara.updateProjectionMatrix();
    }
    const alto = 2 * 12 * Math.tan(12 * Math.PI / 180), px = alto / a, r = hueco.getBoundingClientRect();
    u.uTalla.value = a * motor.getPixelRatio() / (2 * Math.tan(12 * Math.PI / 180));
    const s = Math.min(r.height * px / 3.25, r.width * px / 2.75);
    const m = { s, x: (r.left + r.width / 2 - w / 2) * px, y: (a / 2 - r.top - r.height / 2) * px + .49 * s };
    const f = sitio.listo && !quieta ? .09 : 1;
    for (const k of ["x", "y", "s"]) sitio[k] += (m[k] - sitio[k]) * f;
    sitio.listo = true;
    busto.position.set(sitio.x, sitio.y, 0); busto.scale.setScalar(sitio.s);
    // en pequeño, las pinceladas crecen un poco para que no se quede en polvo
    u.uTalla.value *= sitio.s * Math.max(1, (560 / Math.max(120, sitio.s / px * 3.25)) ** .55);
  }
  addEventListener("pointermove", (e) => { mx = e.clientX / innerWidth * 2 - 1; my = e.clientY / innerHeight * 2 - 1; }, { passive: true });

  let antes = performance.now();
  function pintar(ya) {
    requestAnimationFrame(pintar);
    if (document.hidden) { antes = ya; return; }
    const dt = Math.min(.05, (ya - antes) / 1000); antes = ya;
    medir();
    let cambia = false;
    for (let k = 0; k < 8; k++) {
      const d = meta[k] - u.uNivel.value[k];
      if (Math.abs(d) > .0004) { u.uNivel.value[k] += quieta ? d : d * Math.min(1, dt * 1.6); cambia = true; }
      if (u.uPulso.value[k] > .001) { u.uPulso.value[k] *= Math.exp(-dt * 3.2); cambia = true; }
    }
    boca += (nivel - boca) * Math.min(1, dt * 16);
    u.uBoca.value = boca;
    if (quieta) { if (!cambia && boca < .01 && sucio-- <= 0) return; }
    else {
      u.uT.value += dt;
      const t = u.uT.value;
      giro += ((mx * .32 + Math.sin(t * .35) * .13) - giro) * Math.min(1, dt * 2.2);
      cabeceo += ((my * .09 + (pensando ? -.09 : 0) + boca * .05 + Math.sin(t * .5) * .015) - cabeceo) * Math.min(1, dt * 2.2);
      busto.rotation.set(cabeceo, giro - .16, pensando ? .05 : 0);
    }
    motor.render(escena, camara);
  }
  requestAnimationFrame(pintar);
  addEventListener("resize", () => { sucio = 4; });

  return {
    niveles(n) { TEMAS.forEach((t, k) => { meta[k] = Math.min(1, n[t] ?? 0); }); sucio = 4; },
    pulso(t) { if (!quieta) u.uPulso.value[TEMAS.indexOf(t)] = 1; },
    foco(t) { u.uFoco.value = t ? TEMAS.indexOf(t) : -1; sucio = 4; },
    boca(x) { nivel = x; },
    pensar(si) { pensando = si; },
    /** Dónde cae en la pantalla la zona de un tema. */
    donde(t) {
      const p = centros[TEMAS.indexOf(t)].clone();
      busto.updateMatrixWorld(); p.applyMatrix4(busto.matrixWorld).project(camara);
      return { x: (p.x + 1) / 2 * innerWidth, y: (1 - p.y) / 2 * innerHeight };
    },
  };
}
