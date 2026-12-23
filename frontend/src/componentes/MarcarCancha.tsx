// Los dos momentos en que hay que mirar la imagen: qué franja ocupa la cancha y dónde está cada punto conocido.
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { mensajeDe, pedir, useDatos, type Cancha, type Carga, type Encuadre, type Prueba, type PruebaTramo, type PuntoMarcado } from "../api/cliente";
import { mmss, numero } from "../lib/formato";
import { enumerar, nombreLinea, nombrePunto } from "../lib/referencias";
import { Aviso, Cargando } from "./basicos";
import { Campo } from "./GraficosInforme";

const ruta = (c: Carga) => `/cargas/${encodeURIComponent(c.nombre)}`;

/** El valor, cuando deja de cambiar por un rato: no se pide una imagen por cada paso del deslizador. */
function useQuieto<T>(valor: T, ms: number): T {
  const [quieto, setQuieto] = useState(valor);
  useEffect(() => { const id = setTimeout(() => setQuieto(valor), ms); return () => clearTimeout(id); }, [valor, ms]);
  return quieto;
}

const Momento = ({ t, duracion, onCambio }: { t: number; duracion: number; onCambio: (t: number) => void }) => (
  <label className="momento-del-video">Momento del video: {mmss(t)}<input type="range" min={0} max={Math.floor(duracion)} value={t} onChange={(e) => onCambio(e.target.valueAsNumber)} /></label>
);

const Titulo = ({ children, onVolver }: { children: ReactNode; onVolver: () => void }) => (
  <header className="marcar-titulo"><h1>{children}</h1><button type="button" className="enlace" onClick={onVolver}>Volver a los videos</button></header>
);

/** Dónde se tocó, en píxeles de la imagen. */
function lugar(e: PointerEvent<SVGSVGElement>): { x: number; y: number } {
  const svg = e.currentTarget, { left, top, width, height } = svg.getBoundingClientRect(), v = svg.viewBox.baseVal;
  return { x: v.x + ((e.clientX - left) / width) * v.width, y: v.y + ((e.clientY - top) / height) * v.height };
}

export function ElegirFranja({ carga, onListo, onVolver }: { carga: Carga; onListo: () => void; onVolver: () => void }) {
  const { datos, error, recargar } = useDatos<Encuadre>(`${ruta(carga)}/encuadre`);
  const [t, setT] = useState(Math.round(carga.duracion / 2)), [cambio, setCambio] = useState<{ arriba: number; abajo: number } | null>(null);
  const [ocupado, setOcupado] = useState(false), [fallo, setFallo] = useState<string | null>(null), quieto = useQuieto(t, 200);
  if (error) return <main className="hoja"><Aviso texto={error} reintentar={() => void recargar()} /></main>;
  if (!datos) return <Cargando que="el video" />;
  const { ancho, alto } = datos, { arriba, abajo } = cambio ?? datos, minimo = 100;
  const mover = (borde: "arriba" | "abajo", y: number) => setCambio(borde === "arriba" ? { arriba: Math.max(0, Math.min(Math.round(y), abajo - minimo)), abajo } : { arriba, abajo: Math.min(alto, Math.max(Math.round(y), arriba + minimo)) });
  const arrastrar = (e: PointerEvent<SVGSVGElement>) => { const { y } = lugar(e); mover(Math.abs(y - arriba) < Math.abs(y - abajo) ? "arriba" : "abajo", y); };
  const guardar = async () => {
    setOcupado(true);
    setFallo(null);
    try { await pedir(`${ruta(carga)}/encuadre`, "PUT", { arriba, abajo }); onListo(); } catch (e) { setFallo(mensajeDe(e)); setOcupado(false); }
  };
  return (
    <main className="hoja marcar">
      <Titulo onVolver={onVolver}>Elegí la franja de la cancha</Titulo>
      <p className="nota">Dejá afuera el cielo y la tribuna: el detector ve la imagen achicada, y así cada jugador ocupa más lugar. Tiene que entrar la cancha completa, con las cabezas de los que están del otro lado.</p>
      <svg className="imagen franja" viewBox={`0 0 ${ancho} ${alto}`} role="img" aria-label="El video, con la franja elegida"
           onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); arrastrar(e); }} onPointerMove={(e) => { if (e.buttons) arrastrar(e); }}>
        <image href={`/api${ruta(carga)}/cuadro?t=${quieto}`} width={ancho} height={alto} />
        <path className="afuera" d={`M0 0h${ancho}v${arriba}h${-ancho}zM0 ${abajo}h${ancho}V${alto}H0z`} />
        <path className="borde" d={`M0 ${arriba}h${ancho}M0 ${abajo}h${ancho}`} />
      </svg>
      <div className="marcar-controles">
        <label>Borde de arriba<input type="range" min={0} max={alto} value={arriba} onChange={(e) => mover("arriba", e.target.valueAsNumber)} /></label>
        <label>Borde de abajo<input type="range" min={0} max={alto} value={abajo} onChange={(e) => mover("abajo", e.target.valueAsNumber)} /></label>
        <Momento t={t} duracion={carga.duracion} onCambio={setT} />
      </div>
      {fallo && <Aviso texto={fallo} />}
      <div className="barra"><button type="button" className="principal" disabled={ocupado} onClick={() => void guardar()}>Empezar a procesar</button><small>Después no se puede cambiar sin volver a subir el video.</small></div>
    </main>
  );
}

const PASO = 0.5, LUPA = { ancho: 48, alto: 30 };   // píxeles del video
const FLECHAS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

export function MarcarCancha({ carga, onListo, onVolver }: { carga: Carga; onListo: () => void; onVolver: () => void }) {
  const { datos, error, recargar } = useDatos<Cancha>(`${ruta(carga)}/cancha`);
  if (error) return <main className="hoja"><Aviso texto={error} reintentar={() => void recargar()} /></main>;
  return datos ? <Marcador carga={carga} cancha={datos} onListo={onListo} onVolver={onVolver} /> : <Cargando que="la cancha" />;
}

function Marcador({ carga, cancha, onListo, onVolver }: { carga: Carga; cancha: Cancha; onListo: () => void; onVolver: () => void }) {
  const { ancho, alto, minimo, referencias } = cancha;
  const [t, setT] = useState(Math.round(cancha.t)), [puntos, setPuntos] = useState<PuntoMarcado[]>(cancha.puntos), [elegido, setElegido] = useState<string | null>(null);
  const [prueba, setPrueba] = useState<{ de: string; r: Prueba | null; error: string | null } | null>(null);
  const [revisada, setRevisada] = useState(false), [ocupado, setOcupado] = useState(false), [fallo, setFallo] = useState<string | null>(null);
  const momento = useQuieto(t, 200), foto = `/api${ruta(carga)}/cuadro?t=${momento}`;
  const punto = puntos.find((p) => p.nombre === elegido);

  const poner = (nombre: string, x: number, y: number) => {
    const nuevo = { nombre, x: Math.round(Math.max(0, Math.min(ancho, x)) * 10) / 10, y: Math.round(Math.max(0, Math.min(alto, y)) * 10) / 10 };
    setPuntos((antes) => (antes.some((p) => p.nombre === nombre) ? antes.map((p) => (p.nombre === nombre ? nuevo : p)) : [...antes, nuevo]));
    setRevisada(false);
  };
  const conFlechas = (e: KeyboardEvent) => {
    const f = FLECHAS[e.key];
    if (!f || !elegido) return;
    e.preventDefault();
    const { x, y } = punto ?? { x: ancho / 2, y: alto / 2 }, paso = e.shiftKey ? 20 * PASO : PASO;
    poner(elegido, x + f[0] * paso, y + f[1] * paso);
  };

  // Cada cambio se prueba enseguida: se ve dónde caen todas las líneas de la cancha.
  const pedido = JSON.stringify({ t: momento, puntos }), quieto = useQuieto(pedido, 150), alcanza = puntos.length >= minimo, ultima = useRef("");
  useEffect(() => {
    if (!alcanza || quieto !== pedido) return;
    ultima.current = quieto;
    const anotar = (r: Prueba | null, e: string | null) => { if (ultima.current === quieto) setPrueba({ de: quieto, r, error: e }); };
    pedir<Prueba>(`${ruta(carga)}/cancha/prueba`, "POST", JSON.parse(quieto)).then((r) => anotar(r, null), (e) => anotar(null, mensajeDe(e)));
  }, [quieto, pedido, alcanza, carga]);
  const r = alcanza ? prueba?.r : null, alDia = prueba?.de === pedido;

  const guardar = async (hacer: () => Promise<unknown>, despues?: () => void) => {
    setOcupado(true);
    setFallo(null);
    try { await hacer(); despues?.(); } catch (e) { setFallo(mensajeDe(e)); }
    setOcupado(false);
  };
  const traer = () => guardar(async () => {
    const o = await pedir<{ t: number; puntos: PuntoMarcado[] }>(`${ruta(carga)}/cancha/otro-tiempo`);
    setT(Math.round(o.t));
    setPuntos(o.puntos);
  });

  return (
    <main className={`hoja marcar ${ancho / alto > 2.2 ? "marcar-panoramico" : "marcar-comun"}`}>
      <Titulo onVolver={onVolver}>Marcá la cancha</Titulo>
      <svg className="imagen" viewBox={`0 0 ${ancho} ${alto}`} role="img" aria-label="El video, con las líneas que salen de los puntos marcados"
           data-elegido={elegido !== null || undefined} onPointerDown={(e) => { if (elegido) { const { x, y } = lugar(e); poner(elegido, x, y); } }}>
        <image href={foto} width={ancho} height={alto} />
        {r && <Lineas r={r} />}
        {puntos.map((p) => <Cruz key={p.nombre} {...p} radio={ancho / 130} elegido={p.nombre === elegido} />)}
      </svg>
      <Momento t={t} duracion={carga.duracion} onCambio={setT} />
      <div className="marcar-cuerpo">
        <section className="esquema" role="group" aria-label="Puntos de la cancha">
          <Campo medidas={cancha.medidas}>{null}</Campo>
          {Object.entries(referencias).map(([n, [x, y]]) => (
            <button key={n} type="button" title={nombrePunto(n)} aria-label={nombrePunto(n)} aria-pressed={n === elegido} className={puntos.some((p) => p.nombre === n) ? "marcado" : undefined}
                    style={{ left: `${((x + 2) / (Number(cancha.medidas.largo) + 4)) * 100}%`, top: `${((y + 2) / (Number(cancha.medidas.ancho) + 4)) * 100}%` }}
                    onClick={() => setElegido(n)} onKeyDown={conFlechas} />
          ))}
        </section>
        <section className="marcar-lado">
          {!elegido ? <div className="marcar-control">
            <p>Elegí un punto en el dibujo y tocá ese mismo lugar en la imagen. Marcá solo lo que se ve.</p>
            <p>Con {minimo} puntos alcanza para probar. Con 8 o 9, repartidos por toda la cancha, queda mucho mejor.</p>
            {carga.tiempo === 2 && !puntos.length && <p>Si el primer tiempo ya está marcado, podés traer sus puntos.</p>}
          </div> : <div className="marcar-control">
            <h2>{nombrePunto(elegido)}</h2>
            {punto ? <><svg className="lupa" viewBox={`${punto.x - LUPA.ancho / 2} ${punto.y - LUPA.alto / 2} ${LUPA.ancho} ${LUPA.alto}`} tabIndex={0} role="group" aria-label="Lupa: tocá o usá las flechas para ajustar"
                 onKeyDown={conFlechas} onPointerDown={(e) => { const { x, y } = lugar(e); poner(elegido, x, y); }}>
              <image href={foto} width={ancho} height={alto} />
              <Cruz {...punto} radio={2.5} elegido />
            </svg>
            <small>Ajustalo tocando acá o con las flechas del teclado, de a medio píxel.</small>
            <button type="button" onClick={() => { setPuntos(puntos.filter((p) => p.nombre !== elegido)); setRevisada(false); }}>Sacar este punto</button></> : <p>Tocá ese lugar en la imagen.</p>}
          </div>}
          <div className="marcar-control">
          {carga.tiempo === 2 && !puntos.length && <button type="button" disabled={ocupado} onClick={() => void traer()}>Traer los puntos del 1.er tiempo</button>}
          <div className="marcar-control" role="status">
            <p className="nota">{alcanza ? `${puntos.length} puntos marcados.` : `${puntos.length} de ${minimo} puntos.`}</p>
            {!alcanza ? null : prueba?.error ? <p className="error">{prueba.error}</p> : r ? <Resultado r={r} /> : <p>Probando…</p>}
          </div>
          {r && r.veredicto !== "ok" && <Revisada valor={revisada} onCambio={setRevisada} />}
          {fallo && <Aviso texto={fallo} />}
          <button type="button" className="principal" disabled={ocupado || !r || !alDia || (r.veredicto !== "ok" && !revisada)}
                  onClick={() => void guardar(() => pedir(`${ruta(carga)}/cancha`, "PUT", { t: momento, puntos, revisada }), onListo)}>Guardar la cancha</button>
          </div>
        </section>
      </div>
    </main>
  );
}

/** La cámara se movió en medio del video: cómo quedarían las líneas en esa parte, para que alguien las mire antes de usarla. */
export function CorregirTramo({ carga, desde, onListo, onVolver }: { carga: Carga; desde: number; onListo: () => void; onVolver: () => void }) {
  const { datos: r, error } = useDatos<PruebaTramo>(`${ruta(carga)}/tramo?desde=${desde}`);
  const [revisada, setRevisada] = useState(false), [ocupado, setOcupado] = useState(false), [fallo, setFallo] = useState<string | null>(null);
  const usar = async () => {
    setOcupado(true);
    setFallo(null);
    try { await pedir(`${ruta(carga)}/tramo`, "PUT", { desde, revisada }); onListo(); } catch (e) { setFallo(mensajeDe(e)); setOcupado(false); }
  };
  const tam = useDatos<Cancha>(`${ruta(carga)}/cancha`).datos;
  return (
    <main className="hoja marcar">
      <Titulo onVolver={onVolver}>La cámara se movió a los {mmss(desde)}</Titulo>
      {error ? <Aviso texto={error} /> : !r || !tam ? <Cargando que="esa parte del video" /> : <>
        <p className="nota">Así quedan las líneas de la cancha corridas lo mismo que se movió la cámara. Si calzan con las del video, desde ahí las posiciones vuelven a entrar en el análisis.</p>
        <svg className="imagen" viewBox={`0 0 ${tam.ancho} ${tam.alto}`} role="img" aria-label={`El video a los ${mmss(r.t)}, con las líneas de la cancha`}>
          <image href={`/api${ruta(carga)}/cuadro?t=${r.t}`} width={tam.ancho} height={tam.alto} />
          <Lineas r={r} />
        </svg>
        <div className="marcar-control">
          <Resultado r={r} />
          {r.veredicto !== "ok" && <Revisada valor={revisada} onCambio={setRevisada} />}
          {fallo && <Aviso texto={fallo} />}
          <button type="button" className="principal" disabled={ocupado || (r.veredicto !== "ok" && !revisada)} onClick={() => void usar()}>Usar esta parte</button>
        </div>
      </>}
    </main>
  );
}

const Lineas = ({ r }: { r: Prueba }) => Object.entries(r.lineas).map(([n, tramos]) => tramos.map((tramo, i) => (
  <polyline key={`${n}${i}`} className={n in r.corridas ? "linea-corrida" : r.verificadas.includes(n) ? "linea-bien" : "linea-sin-ver"} points={tramo.join(" ")} />
)));

const Revisada = ({ valor, onCambio }: { valor: boolean; onCambio: (v: boolean) => void }) => (
  <label className="en-linea"><input type="checkbox" checked={valor} onChange={(e) => onCambio(e.target.checked)} />Miré la imagen: las líneas dibujadas calzan con las de la cancha</label>
);

const Cruz = ({ x, y, radio, elegido }: PuntoMarcado & { radio: number; elegido: boolean }) => (
  <path className={elegido ? "cruz elegida" : "cruz"} d={`M${x - radio} ${y}h${radio * 0.7}M${x + radio * 0.3} ${y}h${radio * 0.7}M${x} ${y - radio}v${radio * 0.7}M${x} ${y + radio * 0.3}v${radio * 0.7}`} />
);

function Resultado({ r }: { r: Prueba }) {
  const corridas = Object.entries(r.corridas), sinVer = Object.keys(r.lineas).filter((n) => r.lineas[n]!.length && !r.verificadas.includes(n));
  const [peor, cuanto] = Object.entries(r.corrimiento).reduce((a, b) => (b[1] > a[1] ? b : a), ["", 0]);
  const frases: ReactNode[] = [];
  if (r.veredicto === "ok") frases.push(<><strong>Calza.</strong> Las líneas que se ven quedan a {numero(r.error!, 1)} m de las dibujadas.</>);
  else if (r.veredicto === "no_verificable") frases.push(<><strong>No se pudo controlar.</strong> Se ven pocas líneas en este momento del video. Probá en otro o mirá vos si calzan.</>);
  // El control confunde a veces la base de los carteles con una línea (medido, decisiones.md): dice qué mirar, no que esté mal.
  else if (corridas.length) frases.push(<><strong>Revisá la imagen.</strong> {corridas.length > 1 ? "Hay líneas que no coinciden con las dibujadas" : "Hay una línea que no coincide con la dibujada"}: {enumerar(corridas.map(([n, m]) => `${nombreLinea(n)}, a ${numero(m, 1)} m`))}. Si lo que se ve ahí es el borde de los carteles, no es un error. Si es la cancha, así no sirve.</>);
  else frases.push(<><strong>No calza.</strong> Las líneas dibujadas no coinciden con las de la imagen.</>);
  if (cuanto > 0.5) frases.push(<>El punto que menos coincide con los demás es «{nombrePunto(peor)}», por {numero(cuanto, 1)} m.</>);
  if (sinVer.length && r.veredicto !== "no_verificable") frases.push(<>Sin controlar, punteadas: {enumerar(sinVer.map(nombreLinea))}. Mirá si calzan.</>);
  return <>{frases.map((f, i) => <p key={i}>{f}</p>)}</>;
}
