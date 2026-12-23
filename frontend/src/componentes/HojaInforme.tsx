import type { ReactNode } from "react";
import type { Equipo, InformeTiempo } from "../api/cliente";
import { mmss, nombrePatron, numero, TIEMPOS } from "../lib/formato";
import { claveEstirado, claveUtil, loPrincipal, nombrar, type Borrador } from "../lib/informe";
import { Aviso, Escudo, Vacio } from "./basicos";
import { Jugada, Mapas, MinutoAMinuto, Tags } from "./GraficosInforme";

export interface DatosHoja { nombre: string; tiempos: InformeTiempo[]; borrador: Borrador }
export interface Edicion { cambiar: (parte: Partial<Borrador>) => void; irA: (t: number, tracks: number[], enTiempo: string) => void }

const porciento = (x: number) => `${numero(100 * x)} %`;

/** El informe: en el sistema, con casillas y saltos al video (`edicion`); en la página que se comparte, sin ellos. */
export function HojaInforme({ nombre, tiempos, borrador: { conclusiones, fuera, nombres }, edicion, children }: DatosHoja & { edicion?: Edicion; children: ReactNode }) {
  const n = nombrar(nombres);
  const casilla = (clave: string, que: string, contenido: ReactNode) => !edicion ? contenido : (
    <label className="en-linea">
      <input type="checkbox" checked={!fuera.includes(clave)} aria-label={`Incluir: ${que}`}
             onChange={() => edicion.cambiar({ fuera: fuera.includes(clave) ? fuera.filter((f) => f !== clave) : [...fuera, clave] })} />
      {contenido}
    </label>
  );
  const seccion = (clave: string, titulo: string, contenido: ReactNode) => (fuera.includes(clave) && !edicion ? null :
    <section className={fuera.includes(clave) ? "fuera" : undefined}>
      <h2>{casilla(clave, titulo, titulo)}</h2>
      {!fuera.includes(clave) && contenido}
    </section>
  );
  const ficha = (t: InformeTiempo, clave: string, equipo: Equipo | null, segundos: number[], jugada: ReactNode, texto: ReactNode, tracks: number[]) => {
    const cuando = `${t.tiempo ? `${TIEMPOS[t.tiempo]}, ` : ""}${segundos.map(mmss).join(" y ")}`, titulo = `${equipo ? `${n.solo(equipo)}, ` : ""}${cuando}`;
    return (
      <li key={clave} className={fuera.includes(clave) ? "fuera" : undefined}>
        {jugada}
        {casilla(clave, titulo, <strong><Escudo equipo={equipo} /> {titulo}</strong>)}
        <p>{texto}</p>
        {edicion && <span className="acciones no-imprimir">{segundos.map((s) =>
          <button key={s} type="button" aria-label={`Ver ${mmss(s)}${t.tiempo ? ` del ${TIEMPOS[t.tiempo]}` : ""} en el video`} onClick={() => edicion.irA(s, tracks, t.match_name)}>Ver {mmss(s)}</button>)}</span>}
      </li>
    );
  };
  const nombreJugada = (t: InformeTiempo, e: Equipo | null, s: number) => `${e ? `${n.solo(e)}, ` : ""}${t.tiempo ? `${TIEMPOS[t.tiempo]}, ` : ""}${mmss(s)}`;
  const utiles = tiempos.flatMap((t) => t.utiles.map((u) => ficha(t, claveUtil(t, u), u.equipo, u.inicios,
    <Jugada jugada={u.jugada} equipo={u.equipo} numero={u.numero} nombre={nombreJugada(t, u.equipo, u.inicios[0]!)} />,
    <>{nombrePatron(u.patron)}.{u.comentario && ` “${u.comentario}”`}</>, [u.numero])));
  const estirados = tiempos.flatMap((t) => t.estirado.map((e) => ficha(t, claveEstirado(t, e), e.equipo, [e.inicio],
    <Jugada jugada={e.jugada} equipo={e.equipo} largo={e.profundidad} nombre={nombreJugada(t, e.equipo, e.inicio)} />, <>Unos {numero(e.profundidad)} m de punta a punta.</>, [])));
  const conTags = tiempos.filter((t) => t.tags.length), sinTags = tiempos.filter((t) => !t.tags.length);
  const conBloque = tiempos.filter((t) => t.bloque.some((b) => b.profundidad !== null)), conMinutos = tiempos.some((t) => t.minutos.some((m) => m.home && m.away));
  const estimadas = tiempos.filter((t) => t.detenido.fuente === "estimado");

  return (
    <main className="hoja informe">
      <header className="presentacion"><h1>{nombre}</h1>{children}</header>
      {tiempos.map((t) => t.aviso && <Aviso key={t.match_name} texto={`Ojo con los equipos del ${t.tiempo ? TIEMPOS[t.tiempo] : "partido"}: ${t.aviso}.`} />)}
      {conclusiones.trim() && <section className={edicion ? "solo-imprimir" : undefined}><h2>Conclusiones del cuerpo técnico</h2><p className="conclusiones">{conclusiones}</p></section>}

      {seccion("partido", "Dónde se jugó", !conMinutos ? <Vacio>No se pudo medir: hacen falta los dos equipos separados, y al menos 6 jugadores de cada uno a la vista.</Vacio> : <>
        <p className="leyenda"><span><Escudo equipo="home" /> {n.solo("home")} ataca hacia la derecha →</span><span>← <Escudo equipo="away" /> {n.solo("away")} ataca hacia la izquierda</span></p>
        <MinutoAMinuto tiempos={tiempos} n={n} frases={loPrincipal(tiempos, n)} />
        <p className="nota">Cada barra es un minuto y muestra en qué campo estuvieron parados los dos equipos. No es posesión: el sistema no sabe quién tiene la pelota. Donde no hay barra, el juego estuvo detenido o no se vio lo suficiente. Un equipo queda sin recuadro si faltan más de dos jugadores a la vista.
          {estimadas.length > 0 && ` El juego detenido ${estimadas.length === tiempos.length ? "" : `del ${TIEMPOS[estimadas[0]!.tiempo!]} `}está estimado por el movimiento de los jugadores: nadie tagueó las paradas.`}</p>
      </>)}

      {seccion("utiles", "Para volver a ver", utiles.length ? <>
        <p className="nota">Lo que el cuerpo técnico marcó como útil. En celeste, el jugador y su recorrido en los 15 segundos siguientes; el área es el bloque de sus compañeros.<span className="no-imprimir"> Tocá una cancha para ver la jugada.</span></p>
        <ul className="jugadas">{utiles}</ul>
      </> : <Vacio>Todavía no hay momentos marcados como útiles. Se marcan en Patrones.</Vacio>)}

      {seccion("tags", "Lo que se tagueó", !conTags.length ? <Vacio>En este partido no hay tags.</Vacio> : <>
        <p className="nota">Arriba de cada línea, {n.solo("home")}; abajo, {n.solo("away")}. Cuenta lo que alguien marcó mirando el video, que puede no ser todo lo que pasó.{sinTags.map((t) => ` El ${TIEMPOS[t.tiempo!]} no tiene tags.`)}</p>
        <Tags tiempos={conTags} n={n} />
        {edicion && <p className="acciones no-imprimir">{conTags.map((t) => <a key={t.match_name} href={`#/clips/${encodeURIComponent(t.match_name)}`}>Ver los clips{t.tiempo ? ` del ${TIEMPOS[t.tiempo]}` : ""}</a>)}</p>}
      </>)}

      {tiempos.some((t) => t.mapa.length) && seccion("mapa", "Por dónde anduvo cada equipo", <>
        <p className="nota">Cuanto más grande la marca, más tiempo hubo jugadores ahí, con el juego en marcha y sin contar al arquero.</p>
        <Mapas tiempos={tiempos} n={n} />
      </>)}

      {conBloque.length > 0 && seccion("estirado", "El bloque, en metros", <>
        {estirados.length > 0 && <><p className="nota">Los 15 segundos en que cada equipo estuvo más largo. Que esté largo no quiere decir que esté mal: hay que verlo.</p><ul className="jugadas chicas">{estirados}</ul></>}
        <p className="nota">Lo habitual con el juego en marcha y sin el arquero, cuando se ve al menos a 8 jugadores. Una diferencia de 1 o 2 metros entra en el error de la medición.</p>
        <div className="tabla-ancha" role="region" aria-label="Medidas del bloque" tabIndex={0}><table className="tabla medidas">
          <thead><tr><th scope="col">Equipo</th><th scope="col" className="der">De adelante a atrás</th><th scope="col" className="der">De lado a lado</th><th scope="col" className="der">Se pudo medir en</th></tr></thead>
          <tbody>{conBloque.flatMap((t) => t.bloque.map((b) => <tr key={t.match_name + b.equipo}>
            <th scope="row"><Escudo equipo={b.equipo} /> {n.solo(b.equipo)}{t.tiempo ? `, ${TIEMPOS[t.tiempo]}` : ""}</th>
            <td className="num der">{b.profundidad === null ? "–" : `${numero(b.profundidad)} m`}</td>
            <td className="num der">{b.amplitud === null ? "–" : `${numero(b.amplitud)} m`}</td>
            <td className="num der">{porciento(b.medido)} del juego</td>
          </tr>))}</tbody>
        </table></div>
      </>)}

      <p className="nota">El sistema mide dónde están los jugadores en el video. No sabe quién tiene la pelota ni por qué alguien está donde está.</p>
    </main>
  );
}
