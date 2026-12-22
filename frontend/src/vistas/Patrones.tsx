import { useRef, useState } from "react";
import { mensajeDe, pedir, rutaPartido, useDatos, type Criterios, type Equipo, type Momento, type Momentos, type Opiniones } from "../api/cliente";
import { Aviso, Cargando, Escudo, Opciones, Vacio } from "../componentes/basicos";
import { cuantos, EQUIPOS, fecha, mmss, numero } from "../lib/formato";

type Veredicto = "util" | "correcto" | "no_se_ve";
// Los mismos nombres que en el dashboard: son la evidencia para ajustar criterios, y tienen que ser comparables.
const VEREDICTOS = [["util", "Útil"], ["correcto", "Correcto tácticamente"], ["no_se_ve", "No se ve en el video"]] as const;
const CORTOS = [["util", "Útil"], ["correcto", "Correcto"], ["no_se_ve", "No se ve"]] as const;
const nombreVeredicto = (v: Veredicto | null) => VEREDICTOS.find(([k]) => k === v)?.[1] ?? "Sin calificar";
const PATRONES: Record<string, string> = { desconectado: "Más despegado de su línea que sus compañeros", no_achica: "Se queda atrás cuando su línea sube" };
const titulo = (patron: string) => PATRONES[patron] ?? patron;
const clave = (m: { patron: string; numero: number }) => `${m.patron} ${m.numero}`;

type Perilla = { c: keyof Criterios; nombre: string; ayuda: string; min: number; max: number; paso: number; unidad: string; factor?: number };
const PERILLAS: Perilla[] = [
  { c: "umbral_desconexion", nombre: "Cuánto más despegado que lo típico de su línea", ayuda: "50 % es una vez y media lo típico, en profundidad.", min: 10, max: 150, paso: 5, unidad: "%", factor: 100 },
  { c: "proporcion_desconexion", nombre: "Durante cuánto de su tiempo en cancha", ayuda: "Más bajo muestra desvíos más cortos.", min: 30, max: 95, paso: 5, unidad: "%", factor: 100 },
  { c: "umbral_no_achica_m", nombre: "Cuántos metros se queda atrás de su línea", ayuda: "Cuando el bloque sube.", min: 1, max: 10, paso: 0.5, unidad: "m" },
  { c: "min_fases_ataque", nombre: "Cuántas subidas hay que verle como mínimo", ayuda: "Con menos, puede ser casualidad.", min: 2, max: 8, paso: 1, unidad: "subidas" },
  { c: "proporcion_no_achica", nombre: "En qué parte de esas subidas se queda", ayuda: "Tiene que pasar en más de este porcentaje.", min: 25, max: 90, paso: 5, unidad: "%", factor: 100 },
  { c: "umbral_avance_ms", nombre: "A qué velocidad se considera que el bloque sube", ayuda: "La del centro del equipo.", min: 0.1, max: 1, paso: 0.05, unidad: "m/s" },
  { c: "ventana_pelota_parada_seg", nombre: "Segundos que no cuentan después de una pelota parada", ayuda: "Usa los tags «Pelota parada», desde 5 segundos antes de tocar el botón. En 0, cuenta todo.", min: 0, max: 60, paso: 5, unidad: "s" },
];

export function Patrones({ partido, duracion, puedeRevisar, irA }: { partido: string; duracion: number; puedeRevisar: boolean; irA: (t: number) => void }) {
  const base = `${rutaPartido(partido)}/momentos`;
  const datos = useDatos<Momentos>(base), opiniones = useDatos<Opiniones>("/opiniones");
  const [equipo, setEquipo] = useState<Equipo | "todos">("todos"), [sinDetenido, setSinDetenido] = useState(false);
  const recargar = () => Promise.all([datos.recargar(), opiniones.recargar()]);

  if (!datos.datos) return (
    <main className="hoja"><Encabezado />
      {datos.error ? <Aviso texto={datos.error} reintentar={() => void datos.recargar()} /> : <Cargando que="los momentos. La primera vez puede tardar medio minuto" />}
    </main>
  );
  const { momentos, impedimento, control, no_evaluados, avisos, detenido_fuente, paradas } = datos.datos;
  const visibles = momentos.filter((m) => (equipo === "todos" || m.equipo === equipo) && !(sinDetenido && m.detenido !== null));
  const revisados = visibles.filter((m) => m.revision?.veredicto);
  const comun = { duracion, puedeRevisar, irA, base, onGuardado: recargar, fuente: detenido_fuente };
  return (
    <main className="hoja patrones">
      <Encabezado />
      {datos.error && <Aviso texto={datos.error} reintentar={() => void datos.recargar()} />}
      {impedimento ? <Aviso texto={impedimento} /> : <>
        {control && !control.ok && <Aviso texto={`Ojo con este partido: ${control.motivo}.`} />}
        <div className="barra">
          <Opciones nombre="Equipo" opciones={[["todos", "Los dos equipos"], ["home", "Local"], ["away", "Visitante"]] as const} valor={equipo} onCambio={setEquipo} />
          <label className="en-linea"><input type="checkbox" checked={sinDetenido} onChange={(e) => setSinDetenido(e.target.checked)} />Ocultar los que caen con el juego detenido</label>
        </div>
        <section className="momentos" aria-labelledby="titulo-momentos">
          <h2 id="titulo-momentos">{cuantos(visibles.length, "momento", "momentos")} <small>{visibles.length > 0 && `${revisados.length} con opinión`}</small></h2>
          {!visibles.length && <Vacio>{momentos.length ? "Ninguno con estos filtros." : "En este tiempo ningún jugador se apartó de su línea de forma sostenida."}</Vacio>}
          {visibles.map((m) => <FichaMomento key={clave(m)} m={m} {...comun} />)}
        </section>
        <ProbarCriterios datos={datos.datos} comun={comun} />
      </>}
      {opiniones.datos && <LoQueDijo o={opiniones.datos} />}
      <details>
        <summary>De dónde salen estos momentos</summary>
        <div className="detalle">
          <p>El sistema mide posiciones, no intenciones ni dónde está la pelota. Compara a cada jugador con los compañeros de su línea y marca a los que se apartan durante mucho tiempo.</p>
          <p>{detenido_fuente === "tagueado" ? `El juego detenido sale de ${cuantos(paradas, "parada tagueada", "paradas tagueadas")} en este video.`
            : "El juego detenido está estimado por el movimiento general de los jugadores. Si alguien lo taguea en la Mesa táctica, se usa eso."}</p>
          {control?.ok && <p>Comprobado contra el otro tiempo: {control.motivo}.</p>}
          {avisos.map((a) => <p key={a}>{a}</p>)}
          {no_evaluados.length > 0 && <><p>Lo que no se evaluó, por falta de datos:</p><ul className="puntos">{no_evaluados.map((n) => <li key={n}>{n}</li>)}</ul></>}
        </div>
      </details>
    </main>
  );
}

const Encabezado = () => (
  <header className="presentacion">
    <h1>Momentos para revisar</h1>
    <p>Jugadores que se apartaron de su línea. Puede ser un error o puede estar perfecto: un desmarque, una marca personal, una basculación. Miralo en el video y dejá tu opinión.</p>
  </header>
);

interface Comun { duracion: number; puedeRevisar: boolean; irA: (t: number) => void; base: string; onGuardado: () => Promise<unknown>; fuente: string; criterios?: Criterios }

function FichaMomento({ m, duracion, puedeRevisar, irA, base, onGuardado, fuente, criterios }: { m: Momento } & Comun) {
  const [veredicto, setVeredicto] = useState(m.revision?.veredicto ?? null), [comentario, setComentario] = useState(m.revision?.comentario ?? "");
  const [tramos, setTramos] = useState(() => m.tramos.map((t) => t.revision?.veredicto ?? null));
  const [estado, setEstado] = useState<{ texto: string; error: boolean } | null>(null);
  const guardado = useRef(comentario), cola = useRef(Promise.resolve());
  // De a uno y en orden: vale la última opinión guardada, así que dos toques seguidos no se pueden cruzar.
  const guardar = (ruta: string, cuerpo: object, deshacer: () => void) => {
    setEstado({ texto: "Guardando…", error: false });
    cola.current = cola.current.then(async () => {
      try {
        await pedir(`${base}/${ruta}`, "PUT", { patron: m.patron, numero: m.numero, criterios, ...cuerpo });
        setEstado({ texto: "Guardado", error: false });
        await onGuardado();
      } catch (e) { deshacer(); setEstado({ texto: `No se guardó. ${mensajeDe(e)}`, error: true }); }
    });
  };
  const opinar = (v: Veredicto | null) => { const antes = veredicto; setVeredicto(v); guardado.current = comentario; guardar("revision", { veredicto: v, comentario }, () => setVeredicto(antes)); };
  const comentar = () => {
    if (comentario === guardado.current) return;
    const antes = guardado.current;
    guardado.current = comentario;
    guardar("revision", { veredicto, comentario }, () => { guardado.current = antes; });
  };
  const id = `m-${m.patron}-${m.numero}${criterios ? "-prueba" : ""}`;
  return (
    <article className={`momento ${m.equipo}`} aria-labelledby={id}>
      <div className="momento-que">
        <h3 id={id}><Escudo equipo={m.equipo} />{EQUIPOS[m.equipo]}, número {m.numero}</h3>
        <p className="momento-titulo">{titulo(m.patron)}</p>
        <p className="medida"><strong className="num">{m.patron === "desconectado" ? `${numero((m.valor - 1) * 100)} %` : `${numero(m.valor, 1)} m`}</strong> {m.patron === "desconectado" ? "más separado que lo típico de su línea" : "menos que lo que avanzó su línea"}</p>
        <p className="nota">{m.descripcion.replace(/^Momento para revisar\. /, "").replace(/ Puede ser .*$/, "")}</p>
        {m.mismo_jugador.length > 0 && <p className="nota">Puede ser la misma persona que {m.mismo_jugador.length === 1 ? "el número" : "los números"} {m.mismo_jugador.join(", ")}.</p>}
        {m.detenido !== null && <p className="con-parada">{fuente === "tagueado" ? "Cae con el juego detenido, según lo tagueado" : "Quizás el juego estaba detenido: casi nadie se movía"} ({numero(m.detenido * 100)} % de sus tramos).</p>}
      </div>
      <div className="momento-donde">
        <div className="regla" aria-hidden="true">{m.tramos.map((t) => <i key={t.inicio} style={{ left: `${(100 * t.inicio) / duracion}%`, width: `${(100 * (t.fin - t.inicio)) / duracion}%` }} />)}</div>
        <ul>
          {m.tramos.map((t, i) => (
            <li key={t.inicio}>
              <button type="button" onClick={() => irA(t.inicio)} aria-label={`Ver en la Mesa táctica desde ${mmss(t.inicio)}`}>Ver <span className="num">{mmss(t.inicio)}</span></button>
              <small className="num">{Math.max(1, Math.round(t.fin - t.inicio))} s</small>
              {m.tramos.length > 1 && (puedeRevisar
                ? <Calificar nombre={`Opinión sobre el tramo de ${mmss(t.inicio)}`} opciones={CORTOS} valor={tramos[i] ?? null} onCambio={(v) => {
                    const antes = tramos;
                    setTramos(tramos.map((x, k) => (k === i ? v : x)));
                    guardar("revision-tramo", { inicio: t.inicio, veredicto: v }, () => setTramos(antes));
                  }} />
                : t.revision && <small>{nombreVeredicto(t.revision.veredicto)}, {t.revision.autor ?? "sin dato"}</small>)}
            </li>
          ))}
        </ul>
        {m.ocurrencias > m.tramos.length && <small>Pasó {m.ocurrencias} veces; estas son las {m.tramos.length} primeras.</small>}
        <div className="opinion">
          {puedeRevisar ? <>
            {m.tramos.length > 1 && <strong>En general</strong>}
            <Calificar nombre={`Opinión sobre el número ${m.numero}`} opciones={VEREDICTOS} valor={veredicto} onCambio={opinar} />
            <input aria-label={`Comentario sobre el número ${m.numero}`} placeholder="Comentario, por ejemplo: se abre para recibir" maxLength={500} value={comentario}
                   onChange={(e) => setComentario(e.target.value)} onBlur={comentar} onKeyDown={(e) => { if (e.key === "Enter") comentar(); }} />
          </> : m.revision && <p>{nombreVeredicto(m.revision.veredicto)}{m.revision.comentario && `: «${m.revision.comentario}»`}</p>}
          <small role="status" className={estado?.error ? "error" : undefined}>{estado?.texto ?? (m.revision && `Última opinión: ${m.revision.autor ?? "sin dato"}, ${fecha(m.revision.fecha)}`)}</small>
        </div>
      </div>
    </article>
  );
}

/** Se puede desmarcar: tocar la opinión elegida la saca. */
function Calificar({ nombre, opciones, valor, onCambio }: { nombre: string; opciones: readonly (readonly [Veredicto, string])[]; valor: Veredicto | null; onCambio: (v: Veredicto | null) => void }) {
  return <Opciones nombre={nombre} opciones={opciones} valor={valor as Veredicto} onCambio={(v) => onCambio(v === valor ? null : v)} />;
}

function ProbarCriterios({ datos, comun }: { datos: Momentos; comun: Comun }) {
  const vigentes = datos.criterios as Criterios;
  const [valores, setValores] = useState(vigentes), [prueba, setPrueba] = useState<Momentos | null>(null);
  const [ocupado, setOcupado] = useState(false), [error, setError] = useState<string | null>(null);
  const probar = async (criterios: Criterios) => {
    setOcupado(true);
    setError(null);
    try { setPrueba(await pedir<Momentos>(`${comun.base}/probar`, "POST", criterios)); } catch (e) { setError(mensajeDe(e)); }
    setOcupado(false);
  };
  const cambiados = PERILLAS.some((p) => valores[p.c] !== vigentes[p.c]);
  const hoy = new Set(datos.momentos.map(clave)), probados = new Set(prueba?.momentos.map(clave));
  const nuevos = prueba?.momentos.filter((m) => !hoy.has(clave(m))) ?? [], quedan = prueba?.momentos.filter((m) => hoy.has(clave(m))) ?? [];
  const salen = datos.momentos.filter((m) => !probados.has(clave(m)));
  const renglon = (m: Momento) => <li key={clave(m)}>{EQUIPOS[m.equipo]}, número {m.numero}: {titulo(m.patron).toLowerCase()} <small>{nombreVeredicto(m.revision?.veredicto ?? null)}</small></li>;
  return (
    <details className="probar">
      <summary>Probar otros criterios</summary>
      <div className="detalle">
        <p>Mové los valores para ver qué momentos aparecerían o dejarían de aparecer en este partido. Es una prueba: no cambia lo que ven los demás.</p>
        <form onSubmit={(e) => { e.preventDefault(); void probar(valores); }}>
          <div className="perillas">
            {PERILLAS.map((p) => {
              const f = p.factor ?? 1, valor = Math.round(valores[p.c] * f * 100) / 100, hoyVale = Math.round(vigentes[p.c] * f * 100) / 100;
              return (
                <label key={p.c}>
                  <span>{p.nombre}</span>
                  <output className="num">{numero(valor, p.paso < 0.1 ? 2 : p.paso < 1 ? 1 : 0)} {p.unidad}</output>
                  <input type="range" min={p.min} max={p.max} step={p.paso} value={valor} aria-describedby={`ayuda-${p.c}`} onChange={(e) => setValores({ ...valores, [p.c]: Number(e.target.value) / f })} />
                  <small id={`ayuda-${p.c}`}>{p.ayuda} {valor !== hoyVale && `Hoy: ${numero(hoyVale, p.paso < 0.1 ? 2 : p.paso < 1 ? 1 : 0)}.`}</small>
                </label>
              );
            })}
          </div>
          <small>{datos.pelotas_paradas ? `En este video hay ${cuantos(datos.pelotas_paradas, "pelota parada tagueada", "pelotas paradas tagueadas")}.` : "En este video no hay pelotas paradas tagueadas: el último valor no cambia nada."}</small>
          <div className="pie">
            <button type="button" disabled={ocupado || (!cambiados && !prueba)} onClick={() => { setValores(vigentes); setPrueba(null); }}>Volver a los actuales</button>
            <button className="principal" disabled={ocupado || !cambiados}>{ocupado ? "Probando, puede tardar medio minuto…" : "Probar"}</button>
          </div>
        </form>
        {error && <Aviso texto={error} />}
        {prueba && <section className="momentos" aria-live="polite">
          <h2>{cuantos(prueba.momentos.length, "momento", "momentos")} con esta prueba <small>hoy {datos.momentos.length}</small></h2>
          {salen.length > 0 && <><h3>Dejarían de aparecer</h3><ul className="puntos">{salen.map(renglon)}</ul></>}
          {quedan.length > 0 && <><h3>Se mantienen</h3><ul className="puntos">{quedan.map(renglon)}</ul></>}
          {nuevos.length > 0 && <><h3>Nuevos</h3>{nuevos.map((m) => <FichaMomento key={clave(m)} m={m} {...comun} fuente={prueba.detenido_fuente} criterios={prueba.criterios as Criterios} />)}</>}
        </section>}
      </div>
    </details>
  );
}

function LoQueDijo({ o }: { o: Opiniones }) {
  const tabla = (filas: Opiniones["momentos"], que: string) => (
    <table>
      <caption>{que}</caption>
      <thead><tr><th scope="col">Qué marcó el sistema</th>{VEREDICTOS.map(([v, n]) => <th key={v} scope="col" className="der">{n}</th>)}<th scope="col" className="der">% útil</th></tr></thead>
      <tbody>{filas.map((f) => <tr key={f.patron}><th scope="row">{titulo(f.patron)}</th>{VEREDICTOS.map(([v]) => <td key={v} className="num der">{f[v]}</td>)}<td className="num der">{numero((100 * f.util) / (f.util + f.correcto + f.no_se_ve))} %</td></tr>)}</tbody>
    </table>
  );
  return (
    <details>
      <summary>Lo que opinó el cuerpo técnico en todos los partidos</summary>
      <div className="detalle">
        {!o.momentos.length && !o.tramos.length && !o.comentarios.length && <Vacio>Todavía nadie opinó. Con varias opiniones se puede ver qué criterio le sirve al club.</Vacio>}
        {o.momentos.length > 0 && tabla(o.momentos, "Por momento")}
        {o.tramos.length > 0 && tabla(o.tramos, "Por tramo")}
        {o.comentarios.length > 0 && <><h3>Comentarios</h3><ul className="puntos">{o.comentarios.map((c, i) => <li key={i}>«{c.comentario}» <small>{c.autor ?? "sin dato"}, {c.partido}, número {c.numero}. {nombreVeredicto(c.veredicto)}.</small></li>)}</ul></>}
      </div>
    </details>
  );
}
