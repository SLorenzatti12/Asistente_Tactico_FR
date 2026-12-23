import { useState, type ReactNode } from "react";
import { rutaPartido, useDatos, type InformeTiempo, type Partido } from "../api/cliente";
import { Aviso, Cargando, Escudo, Vacio } from "../componentes/basicos";
import { cuantos, EQUIPOS, mmss, nombrePatron, numero, TIEMPOS } from "../lib/formato";

type Equipo = keyof typeof EQUIPOS;
interface Borrador { conclusiones: string; fuera: string[] }

/** Lo que escribe quien arma el informe, en este navegador: la sesión se cierra sola y no se puede perder. */
function useBorrador(clave: string) {
  const [borrador, setBorrador] = useState<Borrador>(() => JSON.parse(localStorage.getItem(clave) ?? "null") ?? { conclusiones: "", fuera: [] });
  const cambiar = (parte: Partial<Borrador>) => {
    const nuevo = { ...borrador, ...parte };
    localStorage.setItem(clave, JSON.stringify(nuevo));
    setBorrador(nuevo);
  };
  return [borrador, cambiar] as const;
}

const porciento = (x: number) => `${numero(100 * x)} %`;

/** Un borrador armado con reglas fijas: cada dato sale de una medición o de algo que cargó una persona, y dice dónde verlo. */
export function Informe({ partido, usuario, irA }: { partido: Partido; usuario: string; irA: (t: number, tracks: number[], enTiempo: string) => void }) {
  const datos = useDatos<InformeTiempo[]>(`${rutaPartido(partido.tiempos[0]!.match_name)}/informe`);
  const [{ conclusiones, fuera }, cambiar] = useBorrador(`informe ${usuario} ${partido.nombre}`);
  if (datos.error) return <main className="hoja"><Aviso texto={datos.error} reintentar={datos.recargar} /></main>;
  if (!datos.datos) return <main className="hoja"><Cargando que="el informe" /></main>;

  const tiempos = datos.datos;
  const casilla = (clave: string, que: string, contenido: ReactNode) => (
    <label className="en-linea">
      <input type="checkbox" checked={!fuera.includes(clave)} aria-label={`Incluir: ${que}`}
             onChange={() => cambiar({ fuera: fuera.includes(clave) ? fuera.filter((f) => f !== clave) : [...fuera, clave] })} />
      {contenido}
    </label>
  );
  const seccion = (clave: string, titulo: string, contenido: ReactNode) => (
    <section className={fuera.includes(clave) ? "fuera" : undefined}>
      <h2>{casilla(clave, titulo, titulo)}</h2>
      {!fuera.includes(clave) && contenido}
    </section>
  );
  const donde = (t: InformeTiempo) => (t.tiempo ? `${TIEMPOS[t.tiempo]}, ` : "");
  const ver = (t: InformeTiempo, s: number) => (
    <button key={s} type="button" aria-label={`Ver ${mmss(s)}${t.tiempo ? ` del ${TIEMPOS[t.tiempo]}` : ""} en el video`} onClick={() => irA(s, [], t.match_name)}>Ver {mmss(s)}</button>
  );
  const renglon = (t: InformeTiempo, clave: string, equipo: Equipo | null, segundos: number[], texto: ReactNode) => {
    const id = `${t.match_name} ${clave}`, cuando = `${donde(t)}${segundos.map(mmss).join(" y ")}`;
    return (
      <li key={id} className={fuera.includes(id) ? "fuera" : undefined}>
        {casilla(id, `${equipo ? `${EQUIPOS[equipo]}, ` : ""}${cuando}`, <Escudo equipo={equipo} />)}
        <p><strong>{equipo ? `${EQUIPOS[equipo]}, ` : ""}{cuando}.</strong> {texto}</p>
        <span className="acciones no-imprimir">{segundos.map((s) => ver(t, s))}</span>
      </li>
    );
  };

  const tipos = [...new Set(tiempos.flatMap((t) => t.tags.map((g) => g.tipo)))];
  const cuenta = (t: InformeTiempo, tipo: string, equipo: Equipo) => t.tags.find((g) => g.tipo === tipo && g.equipo === equipo)?.cantidad ?? 0;
  const conTags = tiempos.filter((t) => t.tags.length), sinTags = tiempos.filter((t) => !t.tags.length);
  const conBloque = tiempos.filter((t) => t.bloque.some((b) => b.profundidad !== null));
  const estirados = tiempos.flatMap((t) => t.estirado.map((e) => renglon(t, `estirado ${e.equipo} ${e.inicio}`, e.equipo, [e.inicio],
    <>Unos {numero(e.profundidad)} m.</>)));
  const utiles = tiempos.flatMap((t) => t.utiles.map((u) => renglon(t, `util ${u.patron} ${u.numero}`, u.equipo, u.inicios,
    <>{nombrePatron(u.patron)}.{u.comentario && ` “${u.comentario}”`}</>)));

  return (
    <main className="hoja informe">
      <header className="presentacion">
        <h1>{partido.nombre}</h1>
        <div className="no-imprimir">
          <p>Un borrador con lo que midió el sistema y lo que cargó el cuerpo técnico. Revisalo contra el video, destildá lo que no sirva y escribí las conclusiones antes de compartirlo.</p>
          <button type="button" className="principal" onClick={() => print()}>Imprimir o guardar en PDF</button>
        </div>
      </header>
      {tiempos.map((t) => t.aviso && <Aviso key={t.match_name} texto={`Ojo con los equipos del ${t.tiempo ? TIEMPOS[t.tiempo] : "partido"}: ${t.aviso}.`} />)}

      <section className={conclusiones.trim() ? undefined : "no-imprimir"}>
        <h2><label htmlFor="conclusiones">Conclusiones del cuerpo técnico</label></h2>
        <textarea id="conclusiones" className="no-imprimir" rows={5} value={conclusiones} onChange={(e) => cambiar({ conclusiones: e.target.value })} />
        <p className="nota no-imprimir">Queda guardado en este navegador, no en el sistema.</p>
        <p className="solo-imprimir">{conclusiones}</p>
      </section>

      {seccion("partido", "El partido", <ul className="puntos">
        {tiempos.map(({ detenido: d, ...t }) => <li key={t.match_name}>
          {t.tiempo ? `${TIEMPOS[t.tiempo]}: ` : ""}{mmss(t.duracion)} de video. {d.fuente === "tagueado"
            ? `El juego estuvo detenido ${cuantos(d.veces, "vez", "veces")}, ${mmss(d.segundos)} en total (${porciento(d.segundos / t.duracion)}), según lo que se tagueó.`
            : d.veces ? `El juego habría estado detenido ${cuantos(d.veces, "vez", "veces")}, ${mmss(d.segundos)} en total. Es una estimación por el movimiento de los jugadores: nadie tagueó las paradas.`
            : "Nadie tagueó las paradas, y por el movimiento de los jugadores no se nota ninguna."}
        </li>)}
      </ul>)}

      {seccion("utiles", "Lo que el cuerpo técnico marcó como útil", utiles.length ? <ul className="renglones">{utiles}</ul>
        : <Vacio>Todavía no hay momentos marcados como útiles. Se marcan en Patrones.</Vacio>)}

      {seccion("tags", "Lo que se tagueó", !tipos.length ? <Vacio>En este partido no hay tags.</Vacio> : <>
        <p className="nota">Cuenta lo que alguien marcó mirando el video, que puede no ser todo lo que pasó.{sinTags.map((t) => ` El ${TIEMPOS[t.tiempo!]} no tiene tags.`)}</p>
        <div className="tabla-ancha"><table className="tabla">
          <thead>
            {tiempos.length > 1 && <tr><td />{conTags.map((t) => <th key={t.match_name} scope="colgroup" colSpan={2} className="der">{TIEMPOS[t.tiempo!]}</th>)}</tr>}
            <tr><th scope="col">Jugada</th>{conTags.flatMap((t) => (["home", "away"] as const).map((e) => <th key={t.match_name + e} scope="col" className="der"><Escudo equipo={e} /> {EQUIPOS[e]}</th>))}</tr>
          </thead>
          <tbody>{tipos.map((tipo) => <tr key={tipo}><th scope="row">{tipo}</th>
            {conTags.flatMap((t) => (["home", "away"] as const).map((e) => <td key={t.match_name + e} className="num der">{cuenta(t, tipo, e)}</td>))}</tr>)}</tbody>
        </table></div>
        <p className="acciones no-imprimir">{conTags.map((t) => <a key={t.match_name} href={`#/clips/${encodeURIComponent(t.match_name)}`}>Ver los clips{t.tiempo ? ` del ${TIEMPOS[t.tiempo]}` : ""}</a>)}</p>
      </>)}

      {seccion("bloque", "El bloque", !conBloque.length ? <Vacio>No se pudo medir: hacen falta los equipos separados y al menos 8 jugadores de un equipo a la vista durante un minuto.</Vacio> : <>
        <p className="nota">Lo habitual con el juego en marcha, sin el arquero. Se mide cuando hay al menos 8 jugadores del equipo a la vista. Una diferencia de 1 o 2 metros entra en el error de la medición.</p>
        <div className="tabla-ancha"><table className="tabla">
          <thead><tr><th scope="col">Equipo</th><th scope="col" className="der">De adelante a atrás</th><th scope="col" className="der">De lado a lado</th><th scope="col" className="der">Se pudo medir en</th></tr></thead>
          <tbody>{conBloque.flatMap((t) => t.bloque.map((b) => <tr key={t.match_name + b.equipo}>
            <th scope="row"><Escudo equipo={b.equipo} /> {EQUIPOS[b.equipo]}{t.tiempo ? `, ${TIEMPOS[t.tiempo]}` : ""}</th>
            <td className="num der">{b.profundidad === null ? "–" : `${numero(b.profundidad)} m`}</td>
            <td className="num der">{b.amplitud === null ? "–" : `${numero(b.amplitud)} m`}</td>
            <td className="num der">{porciento(b.medido)} del juego</td>
          </tr>))}</tbody>
        </table></div>
      </>)}

      {estirados.length > 0 && seccion("estirado", "Cuándo estuvo más largo el bloque", <>
        <p className="nota">Los momentos de cada equipo, de unos 15 segundos, con más distancia entre el más adelantado y el más atrasado. Que esté largo no quiere decir que esté mal: hay que verlo en el video.</p>
        <ul className="renglones">{estirados}</ul>
      </>)}

      <p className="nota">El sistema mide dónde están los jugadores en el video. No sabe quién tiene la pelota ni por qué alguien está donde está.</p>
    </main>
  );
}
