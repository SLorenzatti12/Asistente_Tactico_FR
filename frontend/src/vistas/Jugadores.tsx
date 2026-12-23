import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import { rutaPartido, useDatos, type Equipo, type Jugador, type Posiciones } from "../api/cliente";
import { Aviso, Cargando, Escudo, Opciones, Vacio } from "../componentes/basicos";
import { coloresDe, dibujarCancha, prepararLienzo, type Medidas } from "../componentes/Cancha";
import { animar } from "../componentes/movimiento";
import { cuantos, EQUIPOS, kmh, mmss, numero } from "../lib/formato";
import { entre } from "../lib/informe";
import { filtrar, ordenar, totales, type Columna } from "../lib/jugadores";

const DURACIONES = [[0, "Todos"], [15, "15 s o más"], [30, "30 s o más"], [60, "1 min o más"]] as const;
const ZONAS = { arquero: "Arquero", defensa: "Defensa", mediocampo: "Mediocampo", ataque: "Ataque" } as const;
const COLUMNAS: [Columna, string][] = [["id", "Número"], ["zona", "Zona"], ["tiempo", "En cancha"], ["distancia", "Metros"], ["vel_prom", "km/h prom."], ["vel_max", "km/h máx."]];
const POR_DEFECTO = { min_cuadros: 10, vel_max: 12, suavizado: 5 };

export function Jugadores({ partido, posiciones, irA }: { partido: string; posiciones: Posiciones; irA: (t: number, tracks: number[]) => void }) {
  const [agrupar, setAgrupar] = useState(true), [ajustes, setAjustes] = useState(POR_DEFECTO);
  const [duracion, setDuracion] = useState<number>(30), [equipo, setEquipo] = useState<Equipo | "todos">("todos");
  const [zona, setZona] = useState<Jugador["zona"] | "todas">("todas"), [buscar, setBuscar] = useState("");
  const [orden, setOrden] = useState<{ por: Columna; asc: boolean }>({ por: "distancia", asc: false });
  const [elegido, setElegido] = useState<number | null>(null);
  const consulta = useDeferredValue(new URLSearchParams({ agrupar: String(agrupar), ...Object.fromEntries(Object.entries(ajustes).map(([k, v]) => [k, String(v)])) }).toString());
  const datos = useDatos<Jugador[]>(`${rutaPartido(partido)}/jugadores?${consulta}`);

  const sinZona = useMemo(() => filtrar(datos.datos ?? [], { duracion, equipo, zona: "todas", buscar }), [datos.datos, duracion, equipo, buscar]);
  const filas = useMemo(() => ordenar(filtrar(sinZona, { duracion, equipo, zona, buscar }), orden.por, orden.asc), [sinZona, duracion, equipo, zona, buscar, orden]);
  const j = filas.find((f) => f.id === elegido) ?? filas[0], t = totales(filas);

  return (
    <main className="hoja jugadores">
      <header className="presentacion">
        <h1>Jugadores</h1>
        <p>Cuánto y dónde se movió cada uno. El sistema pierde de vista a los jugadores cuando se tapan y les da otro número al reaparecer, así que una misma persona puede estar en varias filas.</p>
      </header>
      <div className="barra">
        <Opciones nombre="Tiempo mínimo en cancha" opciones={DURACIONES} valor={duracion} onCambio={setDuracion} />
        <Opciones nombre="Equipo" opciones={[["todos", "Los dos equipos"], ["home", "Local"], ["away", "Visitante"]] as const} valor={equipo} onCambio={setEquipo} />
        <select aria-label="Zona" value={zona} onChange={(e) => setZona(e.target.value as typeof zona)}>
          <option value="todas">Todas las zonas ({sinZona.length})</option>
          {(Object.keys(ZONAS) as Jugador["zona"][]).map((z) => <option key={z} value={z}>{ZONAS[z]} ({sinZona.filter((f) => f.zona === z).length})</option>)}
        </select>
        <input type="search" className="buscar" aria-label="Buscar por número" placeholder="Número" inputMode="numeric" value={buscar} onChange={(e) => setBuscar(e.target.value)} />
      </div>
      {datos.error ? <Aviso texto={datos.error} reintentar={() => void datos.recargar()} /> : !datos.datos ? <Cargando que="los jugadores" /> : (
        <div className="jugadores-cuerpo">
          <section aria-labelledby="titulo-jugadores">
            <h2 id="titulo-jugadores">{cuantos(filas.length, "fila", "filas")} {filas.length > 0 && <small>{numero(t.distancia / 1000, 1)} km en total, {mmss(t.tiempoMedio)} en cancha de promedio</small>}</h2>
            {!filas.length ? <Vacio>Nadie con estos filtros. Probá con menos tiempo en cancha o con todas las zonas.</Vacio> : (
              <div className="tabla-alta">
                <table className="tabla">
                  <thead><tr>
                    {COLUMNAS.map(([c, n]) => (
                      <th key={c} scope="col" className={c === "id" || c === "zona" ? undefined : "der"} aria-sort={orden.por === c ? (orden.asc ? "ascending" : "descending") : undefined}>
                        <button type="button" onClick={() => setOrden({ por: c, asc: orden.por === c ? !orden.asc : c === "id" || c === "zona" })}>{n}</button>
                      </th>
                    ))}
                  </tr></thead>
                  <tbody>
                    {filas.map((f) => (
                      <tr key={f.id} aria-current={f === j || undefined} onClick={() => setElegido(f.id)}>
                        <th scope="row"><button type="button" onClick={() => setElegido(f.id)}><Escudo equipo={f.equipo} /><span className="oculto">{f.equipo ? EQUIPOS[f.equipo] : "Sin equipo"} </span><span className="num">{f.id}</span>{f.numeros.length > 1 && <small>y {f.numeros.length - 1} más</small>}</button></th>
                        <td>{ZONAS[f.zona]}</td><td className="num der">{mmss(f.tiempo)}</td><td className="num der">{numero(f.distancia)}</td>
                        <td className="num der">{kmh(f.vel_prom)}</td><td className="num der">{kmh(f.vel_max)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <details>
              <summary>Cómo se calcula</summary>
              <div className="detalle">
                <p>La velocidad máxima es orientativa: lejos de la cámara, un temblor de la imagen parece un pique. Solo se mide en quienes se vieron 5 segundos seguidos o más. La zona sale del tercio de la cancha donde estuvo, sin tener en cuenta para qué lado ataca su equipo.</p>
                <label className="en-linea"><input type="checkbox" checked={agrupar} onChange={(e) => setAgrupar(e.target.checked)} />Juntar los números que posiblemente son la misma persona</label>
                <div className="perillas">
                  <Ajuste nombre="Descartar a quien se vio en menos de" unidad="cuadros" min={1} max={60} paso={1} valor={ajustes.min_cuadros} onCambio={(v) => setAjustes({ ...ajustes, min_cuadros: v })} />
                  <Ajuste nombre="Velocidad imposible, se descarta desde" unidad="m/s" min={5} max={15} paso={0.5} valor={ajustes.vel_max} onCambio={(v) => setAjustes({ ...ajustes, vel_max: v })} />
                  <Ajuste nombre="Suavizar el temblor de la imagen con" unidad="cuadros" min={0} max={15} paso={1} valor={ajustes.suavizado} onCambio={(v) => setAjustes({ ...ajustes, suavizado: v })} />
                </div>
              </div>
            </details>
          </section>
          {j && <section className="jugador" aria-label={`Número ${j.id}`}>
            <Mapa filas={filas} elegido={j} medidas={posiciones.medidas as Medidas} onElegir={setElegido} />
            <h2><Escudo equipo={j.equipo} />Número {j.id}</h2>
            <p>{j.equipo ? EQUIPOS[j.equipo] : "Sin equipo"}, {ZONAS[j.zona].toLowerCase()}. Estuvo {mmss(j.tiempo)} en cancha desde {mmss(j.inicio)}, recorrió {numero(j.distancia)} m y se movió en {numero(j.rango_x)} × {numero(j.rango_y)} m.</p>
            {j.numeros.length > 1 && <p className="nota">Posiblemente la misma persona, sin confirmar: {j.numeros.join(", ")}.</p>}
            <button type="button" className="principal" onClick={() => irA(j.ver, j.numeros)}>Ver en la Mesa táctica <span className="num">{mmss(j.ver)}</span></button>
          </section>}
        </div>
      )}
    </main>
  );
}

/** Espera a que se suelte: cada valor nuevo vuelve a calcular el partido. */
function Ajuste({ nombre, unidad, min, max, paso, valor, onCambio }: { nombre: string; unidad: string; min: number; max: number; paso: number; valor: number; onCambio: (v: number) => void }) {
  const [v, setV] = useState(valor);
  const soltar = () => { if (v !== valor) onCambio(v); };
  return (
    <label><span>{nombre}</span><output className="num">{numero(v, paso < 1 ? 1 : 0)} {unidad}</output>
      <input type="range" min={min} max={max} step={paso} value={v} onChange={(e) => setV(Number(e.target.value))} onPointerUp={soltar} onKeyUp={soltar} onBlur={soltar} /></label>
  );
}

/** Dónde estuvo, en promedio, cada uno de la lista; del elegido, también cuánto se movió. Al elegir a otro, la marca va hasta él. */
function Mapa({ filas, elegido, medidas, onElegir }: { filas: Jugador[]; elegido: Jugador; medidas: Medidas; onElegir: (id: number) => void }) {
  const ref = useRef<HTMLCanvasElement>(null), marcado = useRef<number[] | null>(null), [ancho, setAncho] = useState(0);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setAncho(e!.contentRect.width));
    o.observe(ref.current!);
    return () => o.disconnect();
  }, []);
  useEffect(() => {
    const listo = prepararLienzo(ref.current!, medidas);
    if (!listo) return;
    const { g, px } = listo, c = coloresDe(ref.current!), color = (f: Jugador) => (f.equipo ? c[f.equipo] : c.otro);
    const marca = (f: Jugador, r: number, x = f.x, y = f.y) => {
      g.beginPath();
      if (f.equipo === "away") g.rect(x - r, y - r, 2 * r, 2 * r); else g.arc(x, y, r, 0, 7);
      g.fillStyle = color(f); g.fill();
    };
    const hasta = [elegido.x, elegido.y, Math.max(elegido.rango_x / 2, 1), Math.max(elegido.rango_y / 2, 1)];
    const desde = marcado.current ?? [elegido.x, elegido.y, 0, 0];
    return animar(320, (k) => {
      const [x, y, rx, ry] = marcado.current = entre(desde, hasta, k) as [number, number, number, number];
      dibujarCancha(g, medidas, c);
      g.globalAlpha = 0.45;
      for (const f of filas) if (f !== elegido) marca(f, 2.5 / px);
      g.beginPath();
      g.ellipse(x, y, rx, ry, 0, 0, 7);
      g.fillStyle = g.strokeStyle = color(elegido);
      g.globalAlpha = 0.25; g.fill();
      g.globalAlpha = 1; g.lineWidth = 1.5 / px; g.stroke();
      marca(elegido, 6 / px, x, y);
      g.strokeStyle = c.tiza; g.lineWidth = 2 / px; g.stroke();
    });
  }, [filas, elegido, medidas, ancho]);
  return (
    <canvas ref={ref} className="cancha" role="img" aria-label={`Posición promedio de ${filas.length} filas. El número ${elegido.id} estuvo a ${numero(elegido.x)} m del arco izquierdo y a ${numero(elegido.y)} m de la banda de arriba.`}
            onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect(), px = r.width / (medidas.largo + 4);
              const x = (e.clientX - r.left) / px - 2, y = (e.clientY - r.top) / px - 2, d = (f: Jugador) => Math.hypot(f.x - x, f.y - y);
              const cerca = filas.reduce((a, b) => (d(b) < d(a) ? b : a));
              if (d(cerca) * px < 16) onElegir(cerca.id);
            }} />
  );
}
