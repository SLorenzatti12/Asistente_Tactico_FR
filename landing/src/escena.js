// El partido simulado como un lugar: arriba, la cancha; debajo, su veta y el testigo con los pasos del proceso.
// Unidades: metros. `s` es la parada de la página (0 = tribuna … 12 = cierre) y puede quedar entre dos.
import * as THREE from "three";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { lim, mezclar, paso } from "./partido.js";
import { A, CIAN, L, NARANJA, TIZA, capas, envolvente, halo, numero, pasto } from "./texturas.js";

const MARGEN = [10, 8], FRENTE = A / 2 + MARGEN[1];   // dónde está la cara del corte
const Y_VETA = -27, ESCALA = .27;                     // altura de la veta, y cuánto mide en ella cada metro de bloque
const Y_TESTIGO = -98, ALTO = 11, SEPARACION = 2.2;   // el testigo de perforación, un tramo por paso
const Y_CIERRE = -238;

// Por dónde pasa la cámara: elevación (grados), distancia, a dónde mira, cuánto se corre la imagen para dejar lugar
// al texto (fracción de la pantalla; en ancho y en angosto) y cuánto se aleja si la pantalla es angosta.
const tramo = (i) => [4, 62, 0, Y_TESTIGO - i * (ALTO + SEPARACION), FRENTE + 12, .17, 0, 0, -.2, .3];
export const CAMINO = [
  [13.5, 104, 0, 1, 0, 0, .2, 0, .2, 0],
  [89.9, 215, 0, 0, 0, .13, .02, 0, -.17, .46],
  [33, 134, 0, 3, 0, .16, .03, 0, -.17, .6],
  [13.5, 153, 0, -26, 38, -.02, 0, 0, -.12, .3],
  [5, 100, 0, -66, FRENTE, .1, 0, 0, 0, 0],
  ...[0, 1, 2, 3, 4, 5].map(tramo),
  [3, 92, 0, -200, FRENTE, 0, 0, 0, 0, 0],
  [0, 108, 0, Y_CIERRE, FRENTE, 0, -.24, 0, -.24, .4],
];

export function crearEscena(canvas, datos, { sombras = 1024, conservar = false } = {}) {
  const dibujante = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance", preserveDrawingBuffer: conservar });
  dibujante.shadowMap.enabled = sombras > 0;
  dibujante.toneMapping = THREE.ACESFilmicToneMapping;
  dibujante.toneMappingExposure = 1.05;
  const escena = new THREE.Scene(), camara = new THREE.PerspectiveCamera(30, 16 / 9, 1, 700), pantalla = new THREE.Vector2(1600, 900);
  escena.background = new THREE.Color(0x0a0b0d);

  const gente = datos.gente.map((j) => { let x = 0, y = 0; return { ...j, x: j.x.map((d) => (x += d) / 10), y: j.y.map((d) => (y += d) / 10) }; });   // vienen como diferencias
  const materiales = [];
  const liso = (color, extra) => new THREE.MeshBasicMaterial({ color, transparent: true, side: THREE.DoubleSide, depthWrite: false, toneMapped: false, ...extra });
  const trazo = (puntos, color, grosor, opacidad = 1, orden = 0) => {
    const m = new LineMaterial({ color, linewidth: grosor, transparent: true, opacity: opacidad, depthWrite: false, resolution: pantalla, toneMapped: false });
    const l = new Line2(new LineGeometry().setPositions(puntos), m);
    l.frustumCulled = false; l.renderOrder = orden; materiales.push([m, grosor]);
    return l;
  };
  /** Cambia los puntos de un trazo sin rehacerlo (la misma cantidad que al crearlo). */
  const mover = (l, p) => {
    const d = l.geometry.attributes.instanceStart.data;
    for (let i = 0; i < p.length - 3; i += 3) for (let k = 0; k < 6; k++) d.array[i * 2 + k] = p[i + k];
    d.needsUpdate = true;
  };
  const instancias = (geometria, material, n) => { const m = new THREE.InstancedMesh(geometria, material, n); m.frustumCulled = false; escena.add(m); return m; };

  // ── La cancha y las cuatro torres ──
  const suelo = new THREE.Mesh(new THREE.PlaneGeometry(L + MARGEN[0] * 2, A + MARGEN[1] * 2), new THREE.MeshLambertMaterial({ map: pasto(...MARGEN), transparent: true, emissive: 0x0e1012 }));
  suelo.renderOrder = -1;
  suelo.material.map.anisotropy = dibujante.capabilities.getMaxAnisotropy();
  suelo.rotation.x = -Math.PI / 2; suelo.receiveShadow = true; escena.add(suelo);
  const ambiente = new THREE.HemisphereLight(0x9fc4d4, 0x0a0f0e, .3); escena.add(ambiente);
  const brillo = halo();
  const torres = [[-65, -43], [65, -43], [-65, 47], [65, 47]].map(([x, z]) => {
    const luz = new THREE.SpotLight(0xe8f4ff, 0, 220, .95, .7, 1.9);
    luz.position.set(x, 27, z); luz.target.position.set(x * .12, 0, z * .1);
    luz.castShadow = sombras > 0; luz.shadow.mapSize.set(sombras, sombras); luz.shadow.camera.near = 10; luz.shadow.camera.far = 160; luz.shadow.bias = -.0006;
    const palo = new THREE.Mesh(new THREE.CylinderGeometry(.22, .4, 27, 8), new THREE.MeshStandardMaterial({ color: 0x39424a, roughness: .7 }));
    palo.position.set(x, 13.5, z);
    const foco = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }), panel = new THREE.InstancedMesh(new THREE.CircleGeometry(.55, 20), foco, 8), m = new THREE.Matrix4();
    for (let i = 0; i < 8; i++) panel.setMatrixAt(i, m.makeTranslation((i % 4 - 1.5) * 1.35, i < 4 ? .7 : -.7, 0));
    panel.position.set(x, 28, z); panel.lookAt(0, 0, 0);
    const aura = new THREE.Sprite(new THREE.SpriteMaterial({ map: brillo, blending: THREE.AdditiveBlending, depthWrite: false }));
    aura.position.set(x * .995, 28, z * .995); aura.scale.setScalar(30);
    escena.add(luz, luz.target, palo, panel, aura);
    return { luz, palo, foco, panel, aura };
  });

  // ── Los jugadores y sus marcas: aro para el local, cuadrado para el visitante ──
  const vacio = new THREE.Object3D(), tinta = new THREE.Color();
  const cuerpos = instancias(new THREE.CapsuleGeometry(.36, 1.15, 6, 14), new THREE.MeshStandardMaterial({ roughness: .8, transparent: true }), gente.length);
  const cabezas = instancias(new THREE.SphereGeometry(.2, 14, 10), new THREE.MeshStandardMaterial({ color: 0xa97c5f, roughness: .9, transparent: true }), gente.length);
  cuerpos.castShadow = cabezas.castShadow = true;
  gente.forEach((j, i) => cuerpos.setColorAt(i, tinta.set(j.arquero ? (j.local ? 0x88b04b : 0xa33b3b) : j.local ? 0xe6ecef : 0x1f3f86)));
  const marcas = [true, false].map((local) => {
    const suyos = gente.filter((j) => j.local === local), color = local ? TIZA : NARANJA;
    return { suyos,
      aro: instancias(local ? new THREE.RingGeometry(1, 1.32, 48) : new THREE.RingGeometry(1.12, 1.55, 4, 1, Math.PI / 4), liso(color), suyos.length),
      lleno: instancias(local ? new THREE.CircleGeometry(1, 40) : new THREE.CircleGeometry(1.12, 4, Math.PI / 4), liso(color), suyos.length) };
  });
  const numeros = gente.map((j) => { const n = new THREE.Sprite(new THREE.SpriteMaterial({ map: numero(j.n), transparent: true, depthTest: false, toneMapped: false })); n.renderOrder = 9; escena.add(n); return n; });

  // ── Los dos bloques, y las cotas del local ──
  const bloques = [true, false].map((local) => {
    const color = local ? TIZA : NARANJA, geo = (n) => new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3)).setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 4).fill(1), 4));
    const pared = new THREE.Mesh(geo(72), liso("#fff", { vertexColors: true })), piso = new THREE.Mesh(geo(36), liso(color)), borde = trazo(new Array(39).fill(0), color, 2);
    pared.frustumCulled = piso.frustumCulled = false; escena.add(pared, piso, borde);
    return { local, color: new THREE.Color(color), pared, piso, borde, largo: 0, ancho: 0 };
  });
  const cotas = [trazo(new Array(18).fill(0), TIZA, 1.5), trazo(new Array(18).fill(0), TIZA, 1.5)]; escena.add(...cotas);

  const medicion = trazo([0, 0, 0, 1, 0, 0], CIAN, 2.5, 1, 8); escena.add(medicion);

  function dibujarBloque(b, puntos, alto, op) {
    const xs = puntos.map((p) => p[0]), zs = puntos.map((p) => p[1]);
    Object.assign(b, { x0: Math.min(...xs), x1: Math.max(...xs), z0: Math.min(...zs), z1: Math.max(...zs) });
    b.largo = b.x1 - b.x0; b.ancho = b.z1 - b.z0;   // las mismas cuentas que medir_bloque()
    b.pared.visible = b.piso.visible = b.borde.visible = op > .01;
    if (op <= .01) return;
    const h = envolvente(puntos), n = h.length, p = b.pared.geometry.attributes, q = b.piso.geometry.attributes.position, { r, g, b: az } = b.color;
    let k = 0;
    for (let i = 0; i < n; i++) {
      const [x1, z1] = h[i], [x2, z2] = h[(i + 1) % n];
      for (const [x, y, z] of [[x1, 0, z1], [x2, 0, z2], [x2, alto, z2], [x1, 0, z1], [x2, alto, z2], [x1, alto, z1]]) { p.position.setXYZ(k, x, y + .1, z); p.color.setXYZW(k++, r, g, az, y ? 0 : .34 * op); }
    }
    b.pared.geometry.setDrawRange(0, k); k = 0;
    for (let i = 1; i < n - 1; i++) for (const c of [0, i, i + 1]) q.setXYZ(k++, h[c][0], .05, h[c][1]);
    b.piso.geometry.setDrawRange(0, k); p.position.needsUpdate = p.color.needsUpdate = q.needsUpdate = true;
    b.piso.material.opacity = .13 * op; b.borde.material.opacity = .9 * op;
    const li = []; for (let i = 0; i <= 12; i++) li.push(h[Math.min(i, n) % n][0], .12, h[Math.min(i, n) % n][1]);
    mover(b.borde, li);
  }

  // ── El corte: la roca, los estratos y la veta (el largo de cada bloque a lo largo del tiempo) ──
  const plancha = (alto, y, z, color) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(L + MARGEN[0] * 2, alto), liso(color)); m.position.set(0, y, z); m.renderOrder = 1; escena.add(m); return m; };
  const corte = [plancha(62, -31, FRENTE + .02, 0x0c0e11), plancha(1.1, -.55, FRENTE + .04, 0x3d7461), plancha(1.6, -1.9, FRENTE + .04, 0x1a2621)];
  const N = datos.veta.length, X = (i) => (i / (N - 1) - .5) * L, detenido = (i) => datos.paradas.some(([a, b]) => i * datos.paso >= a && i * datos.paso <= b);
  const espesor = [0, 1].map((k) => datos.veta.map((_, i) => {
    let suma = 0, peso = 0;
    for (let j = -3; j <= 3; j++) { const p = 4 - Math.abs(j); suma += datos.veta[lim(i + j, 0, N - 1)][k] * p; peso += p; }
    return suma / peso * ESCALA;
  }));
  const barras = instancias(new THREE.PlaneGeometry(1, 1), liso("#fff"), N * 2); barras.renderOrder = 3;
  let dibujada = -1;
  function dibujarVeta(hasta) {   // hasta: qué parte del partido ya se dibujó, de 0 a 1
    if (hasta === dibujada) return;
    dibujada = hasta; vacio.rotation.set(0, 0, 0);
    espesor.forEach((v, k) => v.forEach((entero, i) => {
      const alto = Math.max(.001, entero * paso(hasta * 1.14 - i / N, 0, .14));
      vacio.position.set(X(i), Y_VETA + (k ? -1 : 1) * (alto / 2 + .45), FRENTE + .3); vacio.scale.set(L / N * .42, alto, 1); vacio.updateMatrix(); barras.setMatrixAt(k * N + i, vacio.matrix);
    }));
    barras.instanceMatrix.needsUpdate = true;
  }
  const estratos = [];
  espesor.forEach((v, q) => {
    const signo = q ? -1 : 1, media = v.reduce((a, b) => a + b) / N;
    for (let k = 1; k <= 13; k++) {
      const pts = [], fuerza = Math.pow(1 - k / 14, 1.4) * 2.1;
      for (let i = -15; i < N + 15; i += 1) {
        const fuera = i < 0 ? -i : i > N - 1 ? i - N + 1 : 0;
        pts.push(X(i), Y_VETA + signo * (media + (v[lim(i, 0, N - 1)] - media) * fuerza * Math.exp(-fuera / 14) + .55 + k * .92 + Math.sin(i * .07 + k * .9) * .048 * k), FRENTE + .2);
      }
      const op = .7 * (1 - k / 17), l = trazo(pts, "#8a9199", 1.3, op, 2); l.userData.op = op; escena.add(l); estratos.push(l);
    }
  });
  const eje = trazo([-L / 2 - 10, Y_VETA, FRENTE + .5, L / 2 + 10, Y_VETA, FRENTE + .5], CIAN, 3, 1, 4), aguja = trazo([0, Y_VETA - 13, FRENTE + .6, 0, Y_VETA + 13, FRENTE + .6], CIAN, 2, 1, 6);
  escena.add(eje, aguja);
  const tags = datos.tags.map((tag) => {
    const k = tag.local ? 0 : 1, i = lim(Math.round(tag.t / datos.paso), 0, N - 1), m = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 1.1), liso(tag.local ? TIZA : NARANJA));
    m.position.set(X(tag.t / datos.paso), Y_VETA + (k ? -1 : 1) * (espesor[k][i] + 1.9), FRENTE + .4); m.renderOrder = 5; escena.add(m);
    return m;
  });

  // ── Más abajo: roca, el testigo y la línea del logo ──
  const hondo = [];
  for (let y = -66; y > -226; y -= 5.5) {
    const pts = [], f = Math.sin(y * 7.3);
    for (let x = -110; x <= 110; x += 2) pts.push(x, y + Math.sin(x * .045 + f * 5) * 1.5 + Math.sin(x * .11 + f * 9) * .5, FRENTE - 8);
    const l = trazo(pts, "#8a9199", 1.2, .16 + .07 * f); escena.add(l); hondo.push(l);
  }
  // Los 39 momentos revisados contra el video: 10 sirvieron (la veta), 25 tenían una buena razón y 4 no se veían.
  const rocas = [[10, new THREE.PlaneGeometry(1.5, 1.5), CIAN], [25, new THREE.PlaneGeometry(1.15, 1.15), "#7d858d"], [4, new THREE.RingGeometry(.62, .82, 4, 1, Math.PI / 4), "#7d858d"]];
  const orden = Array.from({ length: 39 }, (_, i) => i * 7 % 39);   // mezclados, pero siempre igual
  let puesto = 0;
  const momentos = rocas.map(([n, forma, color]) => {
    const m = instancias(forma, liso(color), n);
    for (let i = 0; i < n; i++) {
      const c = orden[puesto++], col = c % 8, fila = Math.floor(c / 8);
      vacio.rotation.set(0, 0, 0); vacio.scale.setScalar(1);
      vacio.position.set(col * 3.9 + Math.sin(c * 5.1) * 1.2, -200 + (2 - fila) * 6 + Math.sin(col * .8 + fila) * 1.6 + Math.cos(c * 3.7) * .9, FRENTE + Math.sin(c * 2.3) * 5); vacio.updateMatrix(); m.setMatrixAt(i, vacio.matrix);
    }
    return m;
  });
  const tapa = new THREE.MeshStandardMaterial({ color: 0x14171a, roughness: .6 });
  const testigo = capas({ ...datos, gente }).map((map, i) => {
    const g = new THREE.Group(), m = new THREE.MeshLambertMaterial({ map, toneMapped: false }), cuerpo = new THREE.Mesh(new THREE.CylinderGeometry(9, 9, ALTO, 72, 1, false), [m, tapa, tapa]);
    const aro = [], y = ALTO / 2 + .02; for (let a = 0; a <= 72; a++) aro.push(Math.cos(a / 36 * Math.PI) * 9.03, y, Math.sin(a / 36 * Math.PI) * 9.03);
    const canto = trazo(aro, "#8a9199", 1.5); g.add(cuerpo, canto); g.position.set(0, Y_TESTIGO - i * (ALTO + SEPARACION), FRENTE + 12); escena.add(g);
    return { g, m, canto, cuerpo };
  });
  const relleno = new THREE.DirectionalLight(0xdfefff, 0); relleno.position.set(-34, 26, 60); escena.add(relleno);
  const LOGO = [[-150, 0], [-9.5, 0], [2, -11.5], [2, -4.5], [6.5, 0], [150, 0]];   // el trazo del logo, con la muesca al centro
  const fuerza = (k) => Math.pow(1 - Math.abs(k) / 11, 1.6);
  function puntosCierre(k, muesca) {   // la línea es recta hasta que se hunde la muesca, y los estratos se doblan con ella
    const pts = [];
    if (k) for (let x = -110; x <= 110; x += 1) pts.push(x, Y_CIERRE + k * 3.6 - muesca * fuerza(k) * 5.2 * Math.exp(-(((x - 1) / 7.5) ** 2)), FRENTE);
    else LOGO.forEach(([x, y]) => pts.push(x, Y_CIERRE + y * muesca, FRENTE + .1));
    return pts;
  }
  let hundida = 1;
  const cierre = Array.from({ length: 19 }, (_, i) => i - 9).map((k) => { const l = trazo(puntosCierre(k, 1), k ? "#8a9199" : CIAN, k ? 1.2 : 6, k ? .5 * fuerza(k) : 1, k ? 0 : 2); l.userData = { k, op: k ? .5 * fuerza(k) : 1 }; escena.add(l); return l; });

  // ── Cámara ──
  let ancho = 1600, alto = 900;
  function medir(w, h, dpr) {
    ancho = w; alto = h; dibujante.setPixelRatio(dpr); dibujante.setSize(w, h, false); pantalla.set(w, h);
    const escala = Math.max(.62, Math.min(1.2, h / 900));
    for (const [m, grosor] of materiales) { m.resolution.set(w, h); m.linewidth = grosor * escala; }
    camara.aspect = w / h;
  }
  function mirar(s, fija) {
    const i = Math.min(Math.floor(s), CAMINO.length - 2), v = fija ?? CAMINO[i].map((q, k) => mezclar(q, CAMINO[i + 1][k], paso(s - i, 0, 1)));
    const angosta = ancho < 900, el = v[0] * Math.PI / 180, lejos = v[1] * (1 + Math.max(0, 1.6 / camara.aspect - 1) * v[9]);
    // En la tribuna la imagen tiene que calzar con la del video de fondo, que cubre la pantalla recortándose.
    const cubre = Math.max(1, camara.aspect / (16 / 9)), base = Math.max(alto, ancho * 9 / 16), k = fija ? 1 : paso(s, 0, .8);
    camara.fov = 2 * Math.atan(Math.tan(Math.PI / 12) / mezclar(cubre, 1, k)) * 180 / Math.PI;
    camara.setViewOffset(ancho, alto, -v[angosta ? 7 : 5] * ancho, -v[angosta ? 8 : 6] * mezclar(base, alto, k), ancho, alto);
    camara.up.set(0, Math.cos(el) + .0001, -Math.sin(el)).normalize();
    camara.position.set(v[2], v[3] + Math.sin(el) * lejos, v[4] + Math.cos(el) * lejos); camara.lookAt(v[2], v[3], v[4]);
    camara.updateMatrixWorld();   // los rótulos se ubican antes de dibujar
    return mezclar(camara.position.y, v[3], paso(s, 2, 3));   // debajo del pasto cuenta lo que se mira, no dónde está la cámara
  }

  const lugar = new THREE.Vector3();
  const enPantalla = (x, y, z) => { lugar.set(x, y, z).project(camara); return [(lugar.x + 1) / 2 * ancho, (1 - lugar.y) / 2 * alto]; };
  const cercano = (lista, x, y, radio) => {
    let mejor = -1, distancia = radio;
    lista.forEach((q, i) => { const [a, b] = enPantalla(...q), d = Math.hypot(a - x, b - y); if (d < distancia) { distancia = d; mejor = i; } });
    return mejor;
  };
  return {
    medir, bloques, enPantalla, FRENTE, X: (t) => X(t / datos.paso),
    /** Lo que mide la línea cian en la vista de arriba: metros, y dónde va el rótulo. */
    medida: { metros: 0, x: 0, y: 0 },
    /** El jugador que está a mano de ese punto de la pantalla, o -1. */
    jugadorEn: (x, y, radio = 40) => cercano(gente.map((j) => [j.aca[0], 0, j.aca[1]]), x, y, radio),
    /** El tag que está a mano de ese punto de la pantalla, o -1. */
    tagEn: (x, y, radio = 26) => cercano(tags.map((m) => m.position.toArray()), x, y, radio),
    /**
     * s: parada; t: segundo del partido; torresPrendidas: las cuatro, de 0 a 1; marcado: cuánto se ven las marcas;
     * elegido: índice del tag cuyo clip se está viendo, o -1; medido: de qué jugador se mide el rival más cercano, o -1;
     * veta: qué parte del partido ya se dibujó; muesca: cuánto se hundió la del logo. Lo demás es para el video:
     * camaraFija, en vez del camino de la página; barrido: por dónde va la línea que abre las marcas (en metros);
     * agujaEn: segundo que marca la aguja, si no es el de la cancha; estratosCierre: cuánto se ven.
     * Devuelve la altura que muestra el altímetro.
     */
    cuadro({ s, t, torresPrendidas = [1, 1, 1, 1], marcado = 1, elegido = -1, resalte = 1, medido = -1, apagado = .35, veta = paso(s, 2.45, 2.98), muesca = paso(s, 11.45, 12), camaraFija = null, barrido = null, agujaEn = t, estratosCierre = 1 }) {
      const altura = mirar(s, camaraFija);
      const sobre = s < 3.95, debajo = s > 2.2 && s < 4.4;
      const hundido = paso(s, 2.3, 2.8), mapa = paso(s, .68, .95) * (1 - paso(s, 1.08, 1.45)), alzado = paso(s, 1.2, 1.9);
      suelo.visible = cuerpos.visible = cabezas.visible = sobre;
      ambiente.intensity = .06 + .06 * torresPrendidas.reduce((a, b) => a + b) + mapa * .5;
      torres.forEach((q, i) => {
        const on = torresPrendidas[i], fuera = paso(s, .3, .7);
        q.luz.visible = sobre; q.luz.intensity = 9500 * on * (1 - mapa * .62);
        q.palo.visible = q.panel.visible = q.aura.visible = sobre && (s < .72 || s > 2.4); q.foco.color.setScalar(.06 + on); q.aura.material.opacity = on * (1 - fuera + hundido * .4);
      });
      const abre = (x) => { if (barrido === null) return 1; const u = lim((barrido - x) / 9) - 1; return 1 + 2.7 * u ** 3 + 1.7 * u ** 2; };   // llega, se pasa apenas y vuelve
      const k = lim(t * datos.hz, 0, gente[0].x.length - 1.001), i = Math.floor(k), f = k - i, puntos = { true: [], false: [] };
      if (sobre) {
        gente.forEach((j, n) => {
          const x = mezclar(j.x[i], j.x[i + 1], f) - L / 2, z = mezclar(j.y[i], j.y[i + 1], f) - A / 2;
          j.aca = [x, z]; if (!j.arquero) puntos[j.local].push(j.aca);
          vacio.rotation.set(0, 0, 0); vacio.scale.setScalar(1); vacio.position.set(x, 1, z); vacio.updateMatrix(); cuerpos.setMatrixAt(n, vacio.matrix);
          vacio.position.y = 2.05; vacio.updateMatrix(); cabezas.setMatrixAt(n, vacio.matrix);
          const num = numeros[n], op = marcado * (1 - hundido) * (j.arquero ? 1 - alzado : 1); num.visible = op * abre(x) > .01; num.material.opacity = op * abre(x);
          num.position.set(x, mezclar(3.7, .3, mapa), z + mezclar(0, -2.9, mapa)); num.scale.set(5.2, 3.25, 1).multiplyScalar(mezclar(.62, .9, mapa) * (ancho < 900 ? 1.5 : 1));
        });
        cuerpos.instanceMatrix.needsUpdate = cabezas.instanceMatrix.needsUpdate = true;
        cuerpos.material.opacity = cabezas.material.opacity = 1 - mapa; cuerpos.visible = cabezas.visible = mapa < .98;
        bloques.forEach((b) => dibujarBloque(b, puntos[b.local], 9 * (mapa ? .4 : 1) * mezclar(.4, 1, alzado), paso(s, .55, .9) * (1 - hundido)));
      } else bloques.forEach((b) => { b.pared.visible = b.piso.visible = b.borde.visible = false; });
      if (!sobre) numeros.forEach((n) => { n.visible = false; });
      for (const { suyos, aro, lleno } of marcas) {
        aro.visible = sobre && marcado > .01; lleno.visible = sobre && mapa > .01; aro.material.opacity = marcado; lleno.material.opacity = mapa;
        if (!sobre) continue;
        suyos.forEach((j, n) => {
          vacio.rotation.set(-Math.PI / 2, 0, 0); vacio.position.set(j.aca[0], .07, j.aca[1]); vacio.scale.setScalar(Math.max(0, abre(j.aca[0])) * (1 + mapa * .12) * (j.arquero ? 1 - alzado : 1)); vacio.updateMatrix(); aro.setMatrixAt(n, vacio.matrix);
          vacio.position.y = .06; vacio.scale.setScalar(j.arquero ? 0 : 1); vacio.updateMatrix(); lleno.setMatrixAt(n, vacio.matrix);
        });
        aro.instanceMatrix.needsUpdate = lleno.instanceMatrix.needsUpdate = true;
      }
      const c = bloques[0], acotado = sobre ? paso(s, 1.5, 1.85) * (1 - paso(s, 2.12, 2.35)) : 0;
      cotas.forEach((l) => { l.visible = acotado > .01; l.material.opacity = acotado; });
      if (acotado > .01) {
        const z = c.z1 + 3.5, x = c.x0 - 3.5;
        mover(cotas[0], [c.x0, .1, z - 1, c.x0, .1, z + 1, c.x0, .1, z, c.x1, .1, z, c.x1, .1, z + 1, c.x1, .1, z - 1]);
        mover(cotas[1], [x - 1, .1, c.z0, x + 1, .1, c.z0, x, .1, c.z0, x, .1, c.z1, x + 1, .1, c.z1, x - 1, .1, c.z1]);
      }

      const midiendo = sobre && medido >= 0 ? paso(s, .88, .99) * (1 - paso(s, 1.01, 1.12)) : 0;
      medicion.visible = midiendo > .01 || (barrido !== null && Math.abs(barrido) < L / 2);
      if (medicion.visible && midiendo <= .01) { medicion.material.opacity = 1; mover(medicion, [barrido, .15, -A / 2, barrido, .15, A / 2]); }
      else if (medicion.visible) {
        const yo = gente[medido], [x, z] = yo.aca, d = (j) => Math.hypot(j.aca[0] - x, j.aca[1] - z);
        const rival = gente.filter((j) => j.local !== yo.local).reduce((a, b) => (d(b) < d(a) ? b : a));
        medicion.material.opacity = midiendo; mover(medicion, [x, .2, z, rival.aca[0], .2, rival.aca[1]]);
        const [px, py] = enPantalla((x + rival.aca[0]) / 2, 0, (z + rival.aca[1]) / 2); Object.assign(this.medida, { metros: d(rival), x: px, y: py });
      }

      corte.forEach((m) => { m.visible = debajo; m.material.opacity = hundido; });
      [...estratos, eje, aguja, barras, ...tags].forEach((m) => { m.visible = debajo; });
      if (debajo) {
        estratos.forEach((l) => { l.material.opacity = l.userData.op * hundido; }); eje.material.opacity = hundido;
        dibujarVeta(veta);
        const asoma = paso(s, 2.6, 2.95), clip = elegido < 0 ? null : datos.tags[elegido];
        aguja.position.x = X(agujaEn / datos.paso); aguja.material.opacity = asoma;
        for (let n = 0; n < N * 2; n++) {
          const j = n % N, si = clip && j * datos.paso >= clip.t - 5 && j * datos.paso <= clip.t + 10;
          tinta.set(si && resalte > .5 ? CIAN : n < N ? TIZA : NARANJA).multiplyScalar(hundido * (si ? mezclar(.62, 1, resalte) : (detenido(j) ? .14 : .62) * (clip ? mezclar(1, apagado, resalte) : 1))); barras.setColorAt(n, tinta);
        }
        barras.instanceColor.needsUpdate = true;
        tags.forEach((m, n) => { m.material.opacity = asoma * paso(veta * 1.2 - datos.tags[n].t / datos.duracion, .1, .16) * (clip && n !== elegido ? mezclar(1, .45, resalte) : 1); const este = n === elegido && resalte > .5; m.material.color.set(este ? CIAN : datos.tags[n].local ? TIZA : NARANJA); m.scale.setScalar((este ? 1.45 : 1) * (ancho < 900 ? 1.7 : 1)); });
      }

      hondo.forEach((l) => { l.visible = s > 3.2 && s < 11.95; });
      relleno.intensity = s > 4 ? 3.1 : 0; if (s > 4.05) ambiente.intensity = 1.1;
      testigo.forEach((q, n) => {
        const cerca = Math.max(0, 1 - Math.abs(s - 5 - n)); q.g.visible = s > 4.05 && s < 11.6; if (!q.g.visible) return;
        q.g.rotation.y = -s * .55 + n * .7 + t * .02; q.m.color.setScalar(mezclar(.34, 1, cerca)); q.canto.material.color.set(cerca > .5 ? CIAN : "#8a9199"); q.canto.material.opacity = mezclar(.4, 1, cerca);
      });
      const enRoca = paso(s, 10.5, 10.95) * (1 - paso(s, 11.25, 11.7));
      momentos.forEach((m, n) => { m.visible = enRoca > .01; m.material.opacity = enRoca; const chica = ancho < 900 ? .56 : 1; m.scale.setScalar(chica); m.position.set(chica < 1 ? -7.7 : 3, chica < 1 ? -78 : 0, FRENTE * (1 - chica)); });
      cierre.forEach((l) => { l.visible = s > 11; l.material.opacity = l.userData.op * (l.userData.k ? estratosCierre : 1); });
      if (s > 11 && muesca !== hundida) { hundida = muesca; cierre.forEach((l) => mover(l, puntosCierre(l.userData.k, muesca))); }
      dibujante.render(escena, camara);
      return altura;
    },
  };
}
