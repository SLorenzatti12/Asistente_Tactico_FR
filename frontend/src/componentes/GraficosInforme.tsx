// Los gráficos del informe van en SVG, no en un lienzo: salen nítidos en papel, toman los colores
// de la hoja de estilos y se ven también donde no corre JavaScript (la página que se comparte).
import { useMemo, useState, type CSSProperties, type ReactNode } from "react";
import type { Equipo, InformeTiempo, Posiciones } from "../api/cliente";
import { medirBloque } from "../lib/bloque";
import { numero, TIEMPOS } from "../lib/formato";
import { contarTags, dondeSeJugo, entre, type Nombres } from "../lib/informe";
import { jugadoresDe, marcasEn } from "../lib/posiciones";
import { Escudo } from "./basicos";
import type { Medidas } from "./Cancha";
import { entrada } from "./movimiento";
import { useCuadros, useReloj } from "./useReloj";

const AMBOS = ["home", "away"] as const;

/** Un reloj que redibuja a React en cada cuadro: alcanza porque se mueve una cancha por vez. */
function useAnimacion(duracion: number) {
  const reloj = useReloj(null, duracion), [t, setT] = useState(0), [andando, setAndando] = useState(false);
  useCuadros(reloj, (ahora) => { setT(ahora); setAndando(reloj.andando); });
  return { t, andando, ir: (a: number) => { reloj.ir(a); setT(a); }, alternar: () => { reloj.alternar(); setAndando(reloj.andando); } };
}

export function Campo({ medidas, etiqueta, children }: { medidas: InformeTiempo["medidas"]; etiqueta?: string; children: ReactNode }) {
  const { largo: L, ancho: W, radio_circulo: r, distancia_penal: penal, ...m } = medidas as Medidas;
  const medialuna = Math.sqrt(Math.max(0, r * r - (m.area_grande_largo - penal) ** 2));
  const area = (x: number, s: 1 | -1, largo: number, ancho: number) => `M${x} ${(W - ancho) / 2}h${s * largo}v${ancho}h${-s * largo}`;
  const lado = (x: number, s: 1 | -1) => area(x, s, m.area_grande_largo, m.area_grande_ancho) + area(x, s, m.area_chica_largo, m.area_chica_ancho)
    + `M${x + s * m.area_grande_largo} ${W / 2 - medialuna}a${r} ${r} 0 0 ${s === 1 ? 1 : 0} 0 ${2 * medialuna}`;
  return (
    <svg className="campo" viewBox={`-2 -2 ${L + 4} ${W + 4}`} {...(etiqueta ? { role: "img", "aria-label": etiqueta } : { "aria-hidden": true })}>
      <rect className="pasto" x={-2} y={-2} width={L + 4} height={W + 4} rx={1.5} />
      <path className="lineas" d={`M0 0h${L}v${W}h${-L}zM${L / 2} 0v${W}M${L / 2 - r} ${W / 2}a${r} ${r} 0 0 1 ${2 * r} 0a${r} ${r} 0 0 1 ${-2 * r} 0${lado(0, 1)}${lado(L, -1)}`} />
      {children}
    </svg>
  );
}

/** Círculo el local, cuadrado el visitante, como en toda la interfaz. */
const Ficha = ({ equipo, x, y, r, clase = "" }: { equipo: Equipo | null; x: number; y: number; r: number; clase?: string }) =>
  equipo === "away" ? <rect className={`relleno away ${clase}`} x={x - 0.9 * r} y={y - 0.9 * r} width={1.8 * r} height={1.8 * r} rx={0.3 * r} />
    : <circle className={`relleno ${equipo ?? "otro"} ${clase}`} cx={x} cy={y} r={r} />;

/** Una franja por tiempo, cada una tan ancha como dura: así todas las filas comparten el reloj. */
function Franjas({ tiempos, alto, children }: { tiempos: InformeTiempo[]; alto: [number, number]; children: (t: InformeTiempo) => ReactNode }) {
  return <div className="franjas" aria-hidden="true">{tiempos.map((t) =>
    <svg key={t.match_name} viewBox={`0 ${alto[0]} ${t.duracion} ${alto[1] - alto[0]}`} preserveAspectRatio="none" style={{ flexGrow: t.duracion }}>{children(t)}</svg>)}</div>;
}

const MINUTOS_POR_SEGUNDO = 2.5;
const mediana = (v: number[]) => [...v].sort((a, b) => a - b)[v.length >> 1]!;

/** Dónde se jugó: la cancha con los dos bloques y, abajo, una barra por minuto hacia el campo en que se jugó. */
export function MinutoAMinuto({ tiempos, n, frases }: { tiempos: InformeTiempo[]; n: Nombres; frases: string[] }) {
  const conDatos = tiempos.filter((t) => t.minutos.length);
  const minutos = useMemo(() => conDatos.flatMap((t) => { const v = dondeSeJugo(t); return t.minutos.map((m, i) => ({ t, i, v: v[i]!, ...m })); }), [tiempos]);
  const [abierto, setAbierto] = useState(false);
  const { t: reloj, andando, ir, alternar } = useAnimacion((minutos.length - 1) / MINUTOS_POR_SEGUNDO);
  const habitual = useMemo(() => {
    const de = (e: Equipo) => {
      const suyos = minutos.flatMap((m) => m[e] ?? []), cajas = suyos.flatMap((b) => (b.caja ? [b.caja] : []));
      return suyos.length ? { centro: [0, 1].map((k) => mediana(suyos.map((b) => b.centro[k]!))), caja: cajas.length ? [0, 1, 2, 3].map((k) => mediana(cajas.map((c) => c[k]!))) : null } : null;
    };
    return { home: de("home"), away: de("away") };
  }, [minutos]);
  if (!minutos.length) return null;

  const pos = Math.min(minutos.length - 1, reloj * MINUTOS_POR_SEGUNDO), a = minutos[Math.floor(pos)]!, b = minutos[Math.ceil(pos)]!, k = pos % 1, actual = k < 0.5 ? a : b;
  const bloque = (e: Equipo) => {
    if (!abierto) return habitual[e];
    const p = a[e], q = b[e];
    if (!p || !q) return actual[e];
    return { centro: entre(p.centro, q.centro, k), caja: p.caja && q.caja ? entre(p.caja, q.caja, k) : actual[e]?.caja ?? null };
  };
  const medidas = minutos[0]!.t.medidas, W = Number(medidas.ancho), { home, away } = { home: bloque("home"), away: bloque("away") };
  const medio = home && away ? (home.centro[0]! + away.centro[0]!) / 2 : null;
  const tope = Math.max(15, Math.ceil(Math.max(...minutos.map((m) => Math.abs(m.v ?? 0))) / 5) * 5);
  const cuando = (m: (typeof minutos)[number]) => `${m.t.tiempo ? `${TIEMPOS[m.t.tiempo]}, m` : "M"}inuto ${m.i + 1}`;
  const donde = (v: number | null) => (v === null ? "no se vio lo suficiente a los dos equipos" : Math.abs(v) < 1 ? "en la mitad de la cancha" : `${numero(Math.abs(v))} m adentro del campo ${n.de(v > 0 ? "away" : "home")}`);
  const antesDe = (t: InformeTiempo) => conDatos.slice(0, conDatos.indexOf(t)).reduce((x, a) => x + a.minutos.length, 0);
  const elegir = (i: number) => { setAbierto(true); ir(i / MINUTOS_POR_SEGUNDO); };

  return (
    <div className="minuto-a-minuto" ref={entrada}>
      <figure className={andando ? undefined : "de-a-saltos"}>
        <Campo medidas={medidas} etiqueta={`Cancha con el lugar que ocupó cada bloque. ${abierto ? `${cuando(actual)}: ${donde(actual.v)}` : "Lo habitual en el partido"}.`}>
          {AMBOS.map((e) => { const q = e === "home" ? home : away; return q && <g key={e}>
            {q.caja && <rect className={`caja ${e}`} x={q.caja[0]} y={q.caja[2]} width={q.caja[1]! - q.caja[0]!} height={q.caja[3]! - q.caja[2]!} rx={1.5} />}
            <Ficha equipo={e} x={q.centro[0]!} y={q.centro[1]!} r={1.7} />
          </g>; })}
          {medio !== null && <rect className="medio" x={medio - 0.25} y={-2} width={0.5} height={W + 4} />}
        </Campo>
        <figcaption>
          <strong>{abierto ? cuando(actual) : "Lo habitual en el partido"}</strong>
          <span>{abierto ? donde(actual.v) : "Cada recuadro es un bloque sin el arquero; la línea, el medio entre los dos."}</span>
        </figcaption>
        {minutos.length > 1 && <div className="control no-imprimir">
          <button type="button" onClick={() => { setAbierto(true); alternar(); }}>{andando ? "Pausar" : abierto ? "Seguir" : "Ver minuto a minuto"}</button>
          <input type="range" aria-label="Minuto del partido" aria-valuetext={`${cuando(actual)}: ${donde(actual.v)}`} min={0} max={minutos.length - 1} step={1} value={Math.round(pos)} onChange={(e) => elegir(Number(e.target.value))} />
        </div>}
      </figure>
      <ul className="frases">{frases.map((f) => <li key={f}>{f}</li>)}</ul>

      <div className="linea dondes">
        <div className="eje"><span>Campo {n.de("away")}</span><span>Mitad</span><span>Campo {n.de("home")}</span></div>
        <div className="barras" onPointerMove={(e) => {
          const s = (e.target as Element).closest("svg"), m = s && [...s.parentElement!.children].indexOf(s);
          if (andando || !s || m === null) return;
          const r = s.getBoundingClientRect(), tiempo = conDatos[m]!;
          elegir(antesDe(tiempo) + Math.max(0, Math.min(tiempo.minutos.length - 1, Math.floor(((e.clientX - r.left) / r.width) * tiempo.duracion / 60))));
        }}>
          <Franjas tiempos={conDatos} alto={[-tope, tope]}>{(t) => <>
            <path className="base" d={`M0 0H${t.duracion}`} />
            {dondeSeJugo(t).map((v, i) => v === null ? null
              : <rect key={i} className={`barra relleno ${v > 0 ? "home" : "away"}`} style={{ "--i": antesDe(t) + i } as CSSProperties} x={i * 60 + 5} width={Math.max(0, Math.min(50, t.duracion - i * 60 - 5))} y={-Math.max(0, v)} height={Math.max(0.6, Math.abs(v))} />)}
            {abierto && actual.t === t && <path className="cursor" d={`M${(k < 0.5 ? actual.i + k : actual.i - 1 + k) * 60 + 30} ${-tope}V${tope}`} />}
          </>}</Franjas>
        </div>
        <span className="total">{tope} m</span>
      </div>
      <Paradas tiempos={conDatos} />
      <Minutos tiempos={conDatos} />
    </div>
  );
}

function Paradas({ tiempos }: { tiempos: InformeTiempo[] }) {
  const detenido = tiempos.reduce((s, t) => s + t.detenido.tramos.reduce((x, [a, b]) => x + b - a, 0), 0), total = tiempos.reduce((s, t) => s + t.duracion, 0);
  return (
    <div className="linea">
      <span className="eje">Juego detenido</span>
      <Franjas tiempos={tiempos} alto={[0, 10]}>{(t) => <><path className="base" d={`M0 5H${t.duracion}`} />
        {t.detenido.tramos.map(([a, b]) => <rect key={a} className="relleno otro" x={a} width={b - a} y={0} height={10} />)}</>}</Franjas>
      <span className="total">{numero((100 * detenido) / total)} %</span>
    </div>
  );
}

const CADA = 5;   // min

function Minutos({ tiempos }: { tiempos: InformeTiempo[] }) {
  return (
    <div className="linea reloj" aria-hidden="true">
      <span />
      <div className="franjas">{tiempos.map((t) => <div key={t.match_name} style={{ flexGrow: t.duracion }}>
        {Array.from({ length: Math.floor(t.duracion / 60 / CADA) }, (_, i) => <span key={i} style={{ left: `${(100 * (i + 1) * CADA * 60) / t.duracion}%` }}>{(i + 1) * CADA}′</span>)}
        {t.tiempo && <b>{TIEMPOS[t.tiempo]}</b>}
      </div>)}</div>
      <span />
    </div>
  );
}

/** Cada tag en su minuto: arriba de la línea los del local, abajo los del visitante. */
export function Tags({ tiempos, n }: { tiempos: InformeTiempo[]; n: Nombres }) {
  const grosor = tiempos.reduce((s, t) => s + t.duracion, 0) / 250;
  return (
    <div className="tabla-ancha"><table className="tabla tags" ref={entrada}>
      <thead><tr><th scope="col">Jugada</th><td><Minutos tiempos={tiempos} /></td>{AMBOS.map((e) => <th key={e} scope="col" className="der"><Escudo equipo={e} /> {n.solo(e)}</th>)}</tr></thead>
      <tbody>{contarTags(tiempos).map(({ tipo, home, away }) => <tr key={tipo}>
        <th scope="row">{tipo}</th>
        <td><Franjas tiempos={tiempos} alto={[-10, 10]}>{(t) => <><path className="base" d={`M0 0H${t.duracion}`} />
          {t.tags.map((g, i) => g.tipo === tipo && g.equipo && <rect key={i} className={`relleno ${g.equipo}`} x={g.t - grosor / 2} width={grosor} y={g.equipo === "home" ? -10 : 1} height={9} />)}</>}</Franjas></td>
        <td className="num der">{home}</td><td className="num der">{away}</td>
      </tr>)}</tbody>
    </table></div>
  );
}

/** Por dónde anduvo cada equipo: cuanto más grande la marca, más tiempo ahí. */
export function Mapas({ tiempos, n }: { tiempos: InformeTiempo[]; n: Nombres }) {
  return (
    <div className="mapas" ref={entrada}>{AMBOS.flatMap((e) => tiempos.map((t) => {
      const mapa = t.mapa.find((m) => m.equipo === e);
      if (!mapa) return null;
      const L = Number(t.medidas.largo), W = Number(t.medidas.ancho), columnas = 20, filas = mapa.celdas.length / columnas;
      const texto = `${n.solo(e)}${t.tiempo ? `, ${TIEMPOS[t.tiempo]}` : ""}`, rival = `${numero(100 * mapa.en_campo_rival)} % del tiempo en campo rival`;
      return (
        <figure key={e + t.match_name}>
          <Campo medidas={t.medidas} etiqueta={`Por dónde anduvo: ${texto}. ${rival}.`}>
            {/* De a columnas, para que se dibuje desde su arco hacia donde ataca. */}
            {Array.from({ length: columnas }, (_, c) => <g key={c} style={{ "--i": e === "home" ? c : columnas - 1 - c } as CSSProperties}>
              {Array.from({ length: filas }, (_, f) => mapa.celdas[f * columnas + c]!).map((v, f) => v > 0.03 && <Ficha key={f} equipo={e} x={(c + 0.5) * (L / columnas)} y={(f + 0.5) * (W / filas)} r={2.5 * Math.sqrt(v)} />)}
            </g>)}
          </Campo>
          <figcaption><strong><Escudo equipo={e} /> {texto}</strong><span>{rival}. Ataca hacia la {e === "home" ? "derecha →" : "izquierda ←"}</span></figcaption>
        </figure>
      );
    }))}</div>
  );
}

/** Una jugada que se repite sobre la cancha, con la misma orientación que el video.
    Con `numero`: ese jugador, su recorrido y el bloque de sus compañeros. Sin él: el largo del bloque. */
export function Jugada({ jugada: p, equipo, numero: track, largo, nombre }: { jugada: Posiciones; equipo: Equipo | null; numero?: number; largo?: number; nombre: string }) {
  const desde = p.tiempos[0] ?? 0, { t, andando, alternar } = useAnimacion((p.tiempos.at(-1) ?? 0) - desde), [visto, setVisto] = useState(false);
  const arqueros = useMemo(() => new Set(p.arqueros), [p]);
  const bloqueEn = (s: number) => equipo && medirBloque(jugadoresDe(marcasEn(p, s).filter((m) => m.track !== track), equipo, arqueros));
  // Quieta, la imagen tiene que contar la jugada igual: es lo que sale en papel.
  const portada = useMemo(() => largo === undefined ? desde
    : [...p.tiempos].sort((a, b) => Math.abs((bloqueEn(a) || { profundidad: 0 }).profundidad - largo) - Math.abs((bloqueEn(b) || { profundidad: 0 }).profundidad - largo))[0] ?? desde, [p]);
  const recorrido = useMemo(() => {
    const puntos: string[] = [];
    p.desde.slice(0, -1).forEach((a, c) => { for (let i = a; i < p.desde[c + 1]!; i++) if (p.track[i] === track) puntos.push(`${p.x[i]! / 100},${p.y[i]! / 100}`); });
    return puntos.join(" ");
  }, [p, track]);
  const ahora = visto ? desde + t : portada, marcas = marcasEn(p, ahora), bloque = bloqueEn(ahora);
  const xs = bloque ? bloque.contorno.map((q) => q[0]) : [], x0 = Math.min(...xs), x1 = Math.max(...xs), W = Number(p.medidas.ancho);
  return (
    <button type="button" className="jugada" ref={entrada} aria-label={`${andando ? "Pausar" : "Reproducir"} la jugada: ${nombre}`} onClick={() => { setVisto(true); alternar(); }}>
      <Campo medidas={p.medidas}>
        {bloque && xs.length > 0 && equipo && <polygon className={`caja ${equipo}`} points={bloque.contorno.join(" ")} />}
        {track !== undefined && <polyline className="recorrido" pathLength={1} points={recorrido} />}
        {marcas.map((m) => (m.clase === "player" || m.clase === "goalkeeper") && <Ficha key={m.track} equipo={m.equipo} x={m.x} y={m.y} r={m.track === track ? 1.9 : 1.4}
          clase={m.track === track ? "elegido" : m.clase === "goalkeeper" || arqueros.has(m.track) ? "arquero" : equipo && m.equipo !== equipo ? "rival" : ""} />)}
        {largo !== undefined && xs.length > 0 && <g className="medida"><path d={`M${x0} ${W - 6}v4M${x1} ${W - 6}v4M${x0} ${W - 4}H${x1}`} /><text x={(x0 + x1) / 2} y={W - 6}>{numero(visto ? x1 - x0 : largo)} m</text></g>}
        {!andando && <path className="reproducir no-imprimir" d="M-3 -4L5 0L-3 4Z" transform={`translate(${Number(p.medidas.largo) - 7} 8)`} />}
      </Campo>
    </button>
  );
}
