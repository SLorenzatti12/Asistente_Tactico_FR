import { useEffect, useMemo, useRef, useState } from "react";
import { rutaPartido, useDatos, type Equipo, type Evento, type Parada, type Posiciones } from "../api/cliente";
import { Aviso, Cargando, Escudo, Opciones, Vacio } from "../componentes/basicos";
import { JUEGO_DETENIDO } from "../componentes/Tagueo";
import { entrada } from "../componentes/movimiento";
import { useReloj } from "../componentes/useReloj";
import { VideoPartido } from "../componentes/VideoPartido";
import { EQUIPOS, mmss } from "../lib/formato";
import { Transporte } from "./Mesa";

interface Clip { clave: string; tipo: string; equipo: Equipo | null; inicio: number; fin: number; autor: string | null }

export function Clips({ partido, posiciones, tieneVideo }: { partido: string; posiciones: Posiciones; tieneVideo: boolean }) {
  const base = rutaPartido(partido);
  const eventos = useDatos<Evento[]>(`${base}/eventos`), paradas = useDatos<Parada[]>(`${base}/paradas`);
  const [video, setVideo] = useState<HTMLVideoElement | null>(null);
  const reloj = useReloj(video, posiciones.duracion);
  const [ocultos, setOcultos] = useState<ReadonlySet<string>>(new Set());
  const [equipo, setEquipo] = useState<Equipo | "todos">("todos");
  const [cola, setCola] = useState<{ lista: Clip[]; k: number } | null>(null);
  const saltando = useRef(false), caja = useRef<HTMLDivElement>(null);

  const todos = useMemo<Clip[]>(() => [
    ...(eventos.datos ?? []).map((e) => ({ clave: `e${e.id}`, ...e })),
    ...(paradas.datos ?? []).filter((p) => p.fin !== null).map((p) => ({ clave: `p${p.id}`, tipo: JUEGO_DETENIDO, equipo: null, inicio: p.inicio, fin: p.fin!, autor: p.autor })),
  ].sort((a, b) => a.inicio - b.inicio), [eventos.datos, paradas.datos]);
  const tipos = [...new Set(todos.map((c) => c.tipo))];
  // Las paradas no son de un equipo: quedan solo con los dos.
  const clips = todos.filter((c) => !ocultos.has(c.tipo) && (equipo === "todos" || c.equipo === equipo));
  const actual = cola?.lista[cola.k];

  const reproducir = (lista: Clip[], k: number) => { setCola({ lista, k }); caja.current?.scrollIntoView({ block: "start" }); };
  useEffect(() => {
    if (!video || !actual) return;
    saltando.current = true;
    reloj.ir(actual.inicio);
    void video.play().catch(() => {});
    const llego = () => {
      if (saltando.current) { saltando.current = false; return; }
      if (video.currentTime < actual.inicio - 0.5 || video.currentTime > actual.fin + 0.5) setCola(null);   // se fue del clip: corta la secuencia
    };
    const avanza = () => {
      if (saltando.current || video.currentTime < actual.fin) return;
      if (cola.k + 1 < cola.lista.length) setCola({ ...cola, k: cola.k + 1 });
      else { video.pause(); setCola(null); }
    };
    video.addEventListener("seeked", llego);
    video.addEventListener("timeupdate", avanza);
    return () => { video.removeEventListener("seeked", llego); video.removeEventListener("timeupdate", avanza); };
  }, [video, reloj, cola, actual]);

  const error = eventos.error ?? paradas.error;
  if (error) return <main className="hoja"><Aviso texto={error} reintentar={() => { void eventos.recargar(); void paradas.recargar(); }} /></main>;
  if (eventos.cargando || paradas.cargando) return <main className="hoja"><Cargando que="los clips" /></main>;
  if (!todos.length) return <main className="hoja"><h1>Clips</h1><Vacio>Todavía no hay clips. En la Mesa táctica, cada botón guarda uno: desde 5 segundos antes de tocarlo hasta 10 después.</Vacio></main>;

  const cuenta = (tipo: string, e: Equipo) => todos.filter((c) => c.tipo === tipo && c.equipo === e).length;
  const mayor = Math.max(1, ...tipos.flatMap((t) => [cuenta(t, "home"), cuenta(t, "away")]));
  const largo = clips.reduce((s, c) => s + c.fin - c.inicio, 0);
  return (
    <main className="hoja clips">
      <div className="clips-visor" ref={caja}>
        {tieneVideo ? <VideoPartido base={base} posiciones={posiciones} reloj={reloj} video={setVideo} />
          : <Vacio>Este partido no tiene video: los clips se pueden ver en la lista, pero no reproducir.</Vacio>}
        {tieneVideo && <div className="mesa-transporte">
          <Transporte reloj={reloj} duracion={posiciones.duracion} />
          <p className="mensaje" role="status">{actual && `${actual.tipo}${actual.equipo ? `, ${EQUIPOS[actual.equipo]}` : ""}: clip ${cola!.k + 1} de ${cola!.lista.length}, ${mmss(actual.inicio)} a ${mmss(actual.fin)}`}</p>
        </div>}
      </div>
      <div className="clips-cuerpo">
        <section className="clips-filtro">
          <h2>Qué clips ver</h2>
          <Opciones nombre="Equipo" opciones={[["todos", "Los dos equipos"], ["home", "Local"], ["away", "Visitante"]] as const} valor={equipo} onCambio={setEquipo} />
          <ul className="mariposa" ref={entrada}>
            {tipos.map((t) => {
              const l = cuenta(t, "home"), v = cuenta(t, "away"), elegido = !ocultos.has(t);
              return (
                <li key={t}><label>
                  <input type="checkbox" checked={elegido} onChange={() => setOcultos((o) => { const n = new Set(o); if (elegido) n.add(t); else n.delete(t); return n; })} />
                  <span>{t}</span>
                  {t === JUEGO_DETENIDO ? <span className="num solo">{todos.filter((c) => c.tipo === t).length}</span> : <>
                    <span className="num">{l}</span><meter className="local" min={0} max={mayor} value={l} aria-label={`Local: ${l}`} />
                    <meter className="visitante" min={0} max={mayor} value={v} aria-label={`Visitante: ${v}`} /><span className="num">{v}</span></>}
                </label></li>
              );
            })}
          </ul>
        </section>
        <section>
          <header className="clips-titulo">
            <h2>{clips.length === 1 ? "1 clip" : `${clips.length} clips`} <small className="num">{mmss(largo)} en total</small></h2>
            <button type="button" className="principal" disabled={!clips.length || !tieneVideo} onClick={() => reproducir(clips, 0)}>Ver todos seguidos</button>
          </header>
          {!clips.length && <Vacio>Ningún clip con estos filtros.</Vacio>}
          <ol className="lista-clips">
            {clips.map((c, i) => (
              <li key={c.clave} aria-current={actual?.clave === c.clave || undefined}>
                <span className="num">{mmss(c.inicio)}</span><Escudo equipo={c.equipo} />
                <span><strong>{c.tipo}</strong> {c.equipo ? EQUIPOS[c.equipo] : ""}<small>{Math.round(c.fin - c.inicio)} s, tagueado por {c.autor ?? "sin dato"}</small></span>
                <span className="acciones">
                  <button type="button" disabled={!tieneVideo} aria-label={`Ver clip: ${c.tipo}, ${mmss(c.inicio)}`} onClick={() => reproducir([c], 0)}>Ver clip</button>
                  <button type="button" disabled={!tieneVideo} aria-label={`Seguir desde acá: ${c.tipo}, ${mmss(c.inicio)}`} onClick={() => reproducir(clips, i)}>Seguir desde acá</button>
                </span>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </main>
  );
}
