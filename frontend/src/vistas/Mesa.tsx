import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { mensajeDe, pedir, rutaPartido, useDatos, type Equipo, type Evento, type Parada, type Posiciones, type TipoEvento } from "../api/cliente";
import { Aviso, Opciones } from "../componentes/basicos";
import { Cancha, proporcionCancha, TablaBloque, type Medidas } from "../componentes/Cancha";
import { conTransicion } from "../componentes/movimiento";
import { Botonera, EditarBotones, Historial, JUEGO_DETENIDO } from "../componentes/Tagueo";
import { useReloj, useTiempo } from "../componentes/useReloj";
import { Veta } from "../componentes/Veta";
import { VideoPartido } from "../componentes/VideoPartido";
import { medirBloque } from "../lib/bloque";
import { EQUIPOS, mmss } from "../lib/formato";
import { cuadroEn, jugadoresDe, marcasDe } from "../lib/posiciones";
import type { Reloj } from "../lib/reloj";

export interface Salto { id: number; t: number; tracks: number[] }   // tracks: a quién se viene a ver
type Modo = "todo" | "cancha" | "video";
const MODOS = [["todo", "Video y cancha"], ["video", "Solo video"], ["cancha", "Solo cancha"]] as const;
const PANORAMICO = 2.6;   // ancho / alto: con esta cámara, el video va a todo el ancho y la cancha debajo

export function Mesa({ partido, posiciones, tieneVideo, salto, puedeTaguear, volver }: {
  partido: string; posiciones: Posiciones; tieneVideo: boolean; salto: Salto | null; puedeTaguear: boolean; volver: { a: string; ir: () => void } | null;
}) {
  const [video, setVideo] = useState<HTMLVideoElement | null>(null);
  const reloj = useReloj(video, posiciones.duracion);
  const [modo, setModo] = useState<Modo>("todo");
  const [proporcion, setProporcion] = useState(4);   // del video, hasta que se conoce la real
  const [falloVideo, setFalloVideo] = useState(false);
  const [equipo, setEquipo] = useState<Equipo>("home");
  const [mensaje, setMensaje] = useState<{ texto: string; error: boolean } | null>(null);
  const [ocupado, setOcupado] = useState(false), [editandoBotones, setEditandoBotones] = useState(false);
  const cola = useRef(Promise.resolve()), pendientes = useRef(0);

  const base = rutaPartido(partido);
  const eventos = useDatos<Evento[]>(`${base}/eventos`), paradas = useDatos<Parada[]>(`${base}/paradas`);
  const tipos = useDatos<TipoEvento[]>(`/tipos-evento?equipo=${equipo}`);
  const detenido = paradas.datos?.some((p) => p.fin === null) ?? false;

  const saltoHecho = useRef(0);
  useEffect(() => {
    if (!salto || salto.id === saltoHecho.current || (tieneVideo && !video)) return;
    saltoHecho.current = salto.id;
    reloj.ir(salto.t);
    window.scrollTo(0, 0);
  }, [salto, reloj, tieneVideo, video]);

  /** Guarda de a uno y en orden. Los botones se deshabilitan mientras tanto; una tecla espera su turno, para no perder un tag. */
  const guardar = (accion: () => Promise<string>) => {
    pendientes.current++;
    setOcupado(true);
    cola.current = cola.current.then(async () => {
      try { setMensaje({ texto: await accion(), error: false }); }
      catch (e) { setMensaje({ texto: `No se guardó. ${mensajeDe(e)}`, error: true }); }
      finally { if (--pendientes.current === 0) setOcupado(false); }
    });
  };
  // El segundo es el de la pulsación, no el de cuando le toca guardarse.
  const taguear = (tipo: string) => {
    const t = reloj.t;
    guardar(async () => {
      await pedir(`${base}/eventos`, "POST", { tipo, equipo, t });
      await eventos.recargar();
      return `Guardado: ${tipo}, ${EQUIPOS[equipo]}, ${mmss(t)}`;
    });
  };
  const alternarDetenido = () => {
    const t = reloj.t;
    guardar(async () => {
      const p = await pedir<Parada>(`${base}/paradas/alternar`, "POST", { t });
      await paradas.recargar();
      return p.fin === null ? `${JUEGO_DETENIDO} desde ${mmss(p.inicio)}` : `El juego se reanudó en ${mmss(p.fin)}`;
    });
  };

  useAtajos((e) => {
    if (e.key === " ") return () => reloj.alternar();
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") return () => reloj.ir(reloj.t + (e.shiftKey ? 5 : 1) * (e.key === "ArrowLeft" ? -1 : 1));
    if (!puedeTaguear || e.repeat) return null;
    const k = e.key.toLowerCase();
    if (k === "l" || k === "v") return () => setEquipo(k === "l" ? "home" : "away");
    if (k === "d") return alternarDetenido;
    const tipo = /^[1-9]$/.test(k) && tipos.datos?.[Number(k) - 1];
    return tipo ? () => taguear(tipo.nombre) : null;
  });

  const errorEventos = eventos.error ?? paradas.error ?? tipos.error;
  return (
    <main className={`mesa ver-${tieneVideo ? modo : "cancha"} ${proporcion > PANORAMICO ? "panoramico" : "comun"}`}
          style={{ "--video": proporcion, "--cancha": proporcionCancha(posiciones.medidas as Medidas) } as CSSProperties}>
      <div className="mesa-visor">
        {tieneVideo && <VideoPartido base={base} posiciones={posiciones} reloj={reloj} destacados={salto?.tracks} video={setVideo}
                                     onProporcion={setProporcion} onError={() => setFalloVideo(true)} />}
        <div className="mesa-transporte">
          <Transporte reloj={reloj} duracion={posiciones.duracion} />
          <p className={`mensaje ${mensaje?.error ? "error" : ""}`} role="status">{mensaje?.texto}</p>
          {volver && <button type="button" onClick={volver.ir}>Volver a {volver.a}</button>}
          {tieneVideo ? <Opciones nombre="Qué se ve" opciones={MODOS} valor={modo} onCambio={(m) => conTransicion("visor", () => setModo(m))} /> : <small>Este partido no tiene video.</small>}
        </div>
        {falloVideo && <Aviso texto="El navegador no pudo abrir el video. La cancha y los tags siguen funcionando." />}
        <Veta posiciones={posiciones} reloj={reloj} eventos={eventos.datos ?? []} paradas={paradas.datos ?? []} onIr={(t) => reloj.ir(t)} />
        <div className="mesa-cancha">
          <Cancha posiciones={posiciones} reloj={reloj} />
          <div className="mesa-bloque"><BloqueEnVivo posiciones={posiciones} reloj={reloj} /></div>
        </div>
      </div>
      <aside className="mesa-lado">
        {puedeTaguear && <Botonera tipos={tipos.datos ?? []} equipo={equipo} onEquipo={setEquipo} detenido={detenido} ocupado={ocupado} onTag={taguear} onDetenido={alternarDetenido} onEditar={() => setEditandoBotones(true)} />}
        {errorEventos
          ? <Aviso texto={errorEventos} reintentar={() => { void eventos.recargar(); void paradas.recargar(); void tipos.recargar(); }} />
          : <Historial partido={partido} eventos={eventos.datos ?? []} paradas={paradas.datos ?? []} tipos={tipos.datos ?? []} puedeEditar={puedeTaguear}
                       onIr={(t) => reloj.ir(t)} onCambio={() => Promise.all([eventos.recargar(), paradas.recargar()])} />}
        <details className="atajos">
          <summary>Atajos de teclado</summary>
          <dl>
            <dt><kbd>Espacio</kbd></dt><dd>reproducir o pausar</dd>
            <dt><kbd>←</kbd> <kbd>→</kbd></dt><dd>1 segundo; con <kbd>Mayús</kbd>, 5</dd>
            {puedeTaguear && <><dt><kbd>1</kbd> a <kbd>9</kbd></dt><dd>taguear con ese botón</dd>
              <dt><kbd>L</kbd> <kbd>V</kbd></dt><dd>taguear Local o Visitante</dd><dt><kbd>D</kbd></dt><dd>se detuvo o se reanudó el juego</dd></>}
          </dl>
        </details>
        {editandoBotones && <EditarBotones equipo={equipo} tipos={tipos.datos ?? []} onCerrar={() => setEditandoBotones(false)} onCambio={() => Promise.all([tipos.recargar(), eventos.recargar()])} />}
      </aside>
    </main>
  );
}

export function Transporte({ reloj, duracion }: { reloj: Reloj; duracion: number }) {
  const { t, andando } = useTiempo(reloj);
  return (
    <div className="transporte">
      <button type="button" className="principal reproducir" aria-label={andando ? "Pausar" : "Reproducir"} onClick={() => reloj.alternar()}>
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d={andando ? "M3 2h4v12H3zM9 2h4v12H9z" : "M3 1.5v13l11-6.5z"} /></svg>
      </button>
      <span className="ahora num">{mmss(t)}</span><span className="num total">de {mmss(duracion)}</span>
    </div>
  );
}

function BloqueEnVivo({ posiciones, reloj }: { posiciones: Posiciones; reloj: Reloj }) {
  const { t } = useTiempo(reloj);
  const cuadro = cuadroEn(posiciones.tiempos, t);
  const bloques = useMemo(() => {
    const marcas = marcasDe(posiciones, cuadro), arqueros = new Set(posiciones.arqueros);
    return { home: medirBloque(jugadoresDe(marcas, "home", arqueros)), away: medirBloque(jugadoresDe(marcas, "away", arqueros)) };
  }, [posiciones, cuadro]);
  return <TablaBloque bloques={bloques} />;
}

/** Atajos en toda la página, salvo al escribir, con una ventana abierta o con un botón elegido con el teclado. */
function useAtajos(accionDe: (e: KeyboardEvent) => (() => unknown) | null): void {
  const fn = useRef(accionDe);
  useEffect(() => { fn.current = accionDe; });
  useEffect(() => {
    const oir = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]")) return;
      const el = document.activeElement;
      if (el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && el.type !== "range")) return;
      if (e.key === " " && el?.matches("button:focus-visible, summary:focus-visible, a:focus-visible")) return;
      const accion = fn.current(e);
      if (!accion) return;
      e.preventDefault();
      accion();
    };
    document.addEventListener("keydown", oir);
    return () => document.removeEventListener("keydown", oir);
  }, []);
}
