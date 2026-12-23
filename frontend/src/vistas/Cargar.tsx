import { useEffect, useState } from "react";
import { pedir, subirVideo, useDatos, type Carga, type Cargas, type Estadio } from "../api/cliente";
import { Aviso, Cargando, Confirmar, Formulario, Vacio } from "../componentes/basicos";
import { CorregirTramo, ElegirFranja, MarcarCancha } from "../componentes/MarcarCancha";
import { mmss, TIEMPOS } from "../lib/formato";
import { cuantoFalta, enumerar } from "../lib/referencias";

const PASOS = {
  recortar: "Recortando el video", detectar: "Buscando a los jugadores", calibrar: "Controlando la cancha y si la cámara se movió",
  ubicar: "Pasando las posiciones a metros", equipos: "Separando a los equipos por el color de la camiseta",
} as const;
const titulo = (c: Carga) => `${c.partido}, ${TIEMPOS[c.tiempo]}`;

/** Procesar un partido sin la consola. Los pasos los hace la computadora sola; acá se elige la franja, se marca la cancha y se mira el avance. */
export function Cargar({ onListo, abrir }: { onListo: () => void; abrir: (partido: string) => void }) {
  const { datos, error, recargar } = useDatos<Cargas>("/cargas");
  const [ventana, setVentana] = useState<"nuevo" | { quitar: Carga } | null>(null), [en, setEn] = useState<{ que: "franja" | "cancha" | number; nombre: string } | null>(null);   // número: desde qué segundo se movió la cámara
  const andando = datos?.cargas.some((c) => c.estado === "procesando" || c.estado === "en_cola");
  useEffect(() => {
    if (!andando) return;
    const id = setInterval(() => void recargar(), 2000);
    return () => clearInterval(id);
  }, [andando, recargar]);
  // Al terminar uno, aparece en el selector de partidos.
  const listos = datos?.cargas.filter((c) => c.estado === "listo").length;
  useEffect(() => { if (listos) onListo(); }, [listos, onListo]);

  const abierta = en && datos?.cargas.find((c) => c.nombre === en.nombre);
  const volver = () => { setEn(null); scrollTo(0, 0); void recargar(); };
  if (abierta && typeof en.que === "number") return <CorregirTramo carga={abierta} desde={en.que} onListo={volver} onVolver={volver} />;
  if (abierta) return en.que === "franja" ? <ElegirFranja carga={abierta} onListo={volver} onVolver={volver} /> : <MarcarCancha carga={abierta} onListo={volver} onVolver={volver} />;
  const ir = (que: "franja" | "cancha" | number, c: Carga) => { setEn({ que, nombre: c.nombre }); scrollTo(0, 0); };
  return (
    <main className="hoja">
      <header className="presentacion"><h1>Cargar un partido</h1>
        <p>Un video por tiempo, filmado con la cámara quieta. Se procesa en esta computadora: podés cerrar esta página y seguir con otra cosa, pero no apagarla.</p></header>
      {error && <Aviso texto={error} reintentar={() => void recargar()} />}
      {datos?.impedimento && <Aviso texto={`${datos.impedimento} Desde acá no se pueden procesar videos nuevos: hay que completar la instalación.`} />}
      {!datos ? !error && <Cargando que="los videos" /> : <>
        <div className="barra"><button type="button" className="principal" disabled={!!datos.impedimento} onClick={() => setVentana("nuevo")}>Agregar un video</button></div>
        {!datos.cargas.length && <Vacio>Los videos que agregues aparecen acá, con lo que falta de cada uno.</Vacio>}
        {datos.cargas.map((c) => <article key={c.nombre} className="carga" aria-label={titulo(c)}>
          <div><h2>{titulo(c)} <span className="num">{mmss(c.duracion)}</span></h2><Estado c={c} /></div>
          <div className="acciones">
            {c.estado === "encuadre" ? <button type="button" className="principal" onClick={() => ir("franja", c)}>Elegir la franja</button>
              : !c.cancha_marcada && <button type="button" className="principal" onClick={() => ir("cancha", c)}>Marcar la cancha</button>}
            {c.estado === "detenido" && <button type="button" onClick={() => void pedir(`/cargas/${encodeURIComponent(c.nombre)}/continuar`, "POST").finally(recargar)}>Continuar</button>}
            {c.estado === "listo" && <button type="button" className="principal" onClick={() => abrir(c.nombre)}>Abrir el partido</button>}
            {c.sin_calibrar.filter((s) => s.corregible).map((s) => <button key={s.desde} type="button" onClick={() => ir(s.desde, c)}>Corregir desde {mmss(s.desde)}</button>)}
            {c.cancha_marcada && <button type="button" onClick={() => ir("cancha", c)}>Corregir la cancha</button>}
            {c.estado !== "listo" && <button type="button" onClick={() => setVentana({ quitar: c })}>Quitar</button>}
          </div>
        </article>)}
      </>}
      {ventana === "nuevo" && <Nuevo cargas={datos!.cargas} onCerrar={() => setVentana(null)} onSubido={async (c) => { await recargar(); ir("franja", c); }} />}
      {ventana && typeof ventana === "object" && <Confirmar titulo={`Quitar ${titulo(ventana.quitar)}`} accion="Quitar" onCerrar={() => setVentana(null)}
        onConfirmar={async () => { await pedir(`/cargas/${encodeURIComponent(ventana.quitar.nombre)}`, "DELETE"); await recargar(); }}>
        Se borra la copia que se subió y lo que se haya procesado. El archivo original de tu computadora no se toca.</Confirmar>}
    </main>
  );
}

function Estado({ c }: { c: Carga }) {
  if (c.estado === "procesando") return <div className="avance">
    <p role="status">{PASOS[c.paso!]}{c.faltan !== null ? `. Falta ${cuantoFalta(c.faltan)}` : ""}.</p>
    <progress aria-label={PASOS[c.paso!]} max={100} value={c.porcentaje ?? undefined} />
    {!c.cancha_marcada && <small>Mientras tanto podés marcar la cancha.</small>}
  </div>;
  const texto = { encuadre: "Falta elegir qué parte de la imagen ocupa la cancha.", en_cola: "En espera: se procesa un video por vez.", cancha: "Los jugadores ya están. Falta marcar la cancha.",
    detenido: c.error ?? "Quedó por la mitad.", listo: "Listo para usar." }[c.estado];
  return <>
    <p className={c.error ? "error" : undefined}>{texto}</p>
    {c.sin_calibrar.length > 0 && <p className="nota">La cámara se movió: {enumerar(c.sin_calibrar.map((s) => `de ${mmss(s.desde)} a ${mmss(s.hasta)}`))} las posiciones no son confiables y no entran en el análisis.</p>}
  </>;
}

function Nuevo({ cargas, onCerrar, onSubido }: { cargas: Carga[]; onCerrar: () => void; onSubido: (c: Carga) => Promise<void> }) {
  const estadios = useDatos<Estadio[]>("/estadios"), [avance, setAvance] = useState<number | null>(null), [estadio, setEstadio] = useState<string | null>(null);
  // Lo más común es seguir con el segundo tiempo de un partido que ya tiene el primero.
  const incompleto = cargas.find((c) => c.tiempo === 1 && !cargas.some((o) => o.partido === c.partido && o.tiempo === 2));
  const elegido = estadio ?? (estadios.datos?.length ? String(estadios.datos[0]!.id) : "otro");
  if (estadios.error) return <Aviso texto={estadios.error} reintentar={() => void estadios.recargar()} />;
  if (!estadios.datos) return null;
  return (
    <Formulario titulo="Agregar un video" accion="Subir el video" onCerrar={onCerrar} onEnviar={async (f) => {
      let id = elegido;
      if (id === "otro") {
        id = String((await pedir<Estadio>("/estadios", "POST", { nombre: f.get("estadio-nombre"), largo: Number(f.get("largo")), ancho: Number(f.get("ancho")) })).id);
        await estadios.recargar();
        setEstadio(id);   // si la subida falla, el estadio ya quedó creado
      }
      setAvance(0);
      try { await onSubido(await subirVideo({ partido: String(f.get("partido")), tiempo: String(f.get("tiempo")), estadio: id }, f.get("video") as File, setAvance)); } finally { setAvance(null); }
    }}>
      <label>Video<input type="file" name="video" accept="video/*,.mts,.mkv" required /></label>
      <label>Partido<input name="partido" list="partidos-cargados" maxLength={80} placeholder="Local vs Visitante" defaultValue={incompleto?.partido} required autoComplete="off" /></label>
      <datalist id="partidos-cargados">{[...new Set(cargas.map((c) => c.partido))].map((p) => <option key={p} value={p} />)}</datalist>
      <label>Tiempo<select name="tiempo" defaultValue={incompleto ? "2" : "1"}><option value="1">{TIEMPOS[1]}</option><option value="2">{TIEMPOS[2]}</option></select></label>
      <label>Estadio<select value={elegido} onChange={(e) => setEstadio(e.target.value)}>{estadios.datos.map((e) => <option key={e.id} value={e.id}>{e.nombre} ({e.largo} × {e.ancho} m)</option>)}<option value="otro">Otro…</option></select></label>
      {elegido === "otro" && <>
        <label>Nombre del estadio<input name="estadio-nombre" maxLength={80} required /></label>
        <div className="dos"><label>Largo, en metros<input name="largo" type="number" min={80} max={130} step="0.1" required /></label><label>Ancho, en metros<input name="ancho" type="number" min={40} max={100} step="0.1" required /></label></div>
        <small>Preguntalas en el club o medilas: si están mal, todas las distancias salen mal.</small>
      </>}
      {avance !== null && <div className="avance"><p role="status">{avance < 100 ? "Copiando el video…" : "Revisando el video…"}</p><progress aria-label="Subida" max={100} value={avance} /></div>}
    </Formulario>
  );
}
