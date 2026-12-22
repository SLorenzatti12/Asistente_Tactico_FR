import { useState } from "react";
import { mensajeDe, pedir, rutaPartido, type Equipo, type Evento, type Parada, type TipoEvento } from "../api/cliente";
import { EQUIPOS, mmss } from "../lib/formato";
import { Aviso, Dialogo, Escudo, Opciones, Vacio } from "./basicos";

type Fila = { clase: "tag"; t: number; e: Evento } | { clase: "parada"; t: number; p: Parada };
export const JUEGO_DETENIDO = "Juego detenido";
const LOS_DOS = [["home", "Local"], ["away", "Visitante"]] as const;

export function Botonera({ tipos, equipo, onEquipo, detenido, ocupado, onTag, onDetenido }: {
  tipos: TipoEvento[]; equipo: Equipo; onEquipo: (e: Equipo) => void; detenido: boolean; ocupado: boolean;
  onTag: (tipo: string) => void; onDetenido: () => void;
}) {
  return (
    <div className={`botonera ${equipo}`}>
      <Opciones nombre="Equipo que se taguea" opciones={LOS_DOS} valor={equipo} onCambio={onEquipo} />
      <div className="botones">
        {tipos.map((t, i) => (
          <button key={t.nombre} type="button" disabled={ocupado} onClick={() => onTag(t.nombre)}>
            {i < 9 && <kbd>{i + 1}</kbd>}{t.emoji && <span aria-hidden="true">{t.emoji}</span>}{t.nombre}
          </button>
        ))}
      </div>
      <button type="button" className="detenido" aria-pressed={detenido} disabled={ocupado} onClick={onDetenido}>
        <kbd>D</kbd>{detenido ? "Se reanudó el juego" : "Se detuvo el juego"}
      </button>
    </div>
  );
}

/** Los tags y las paradas en orden. Un clic lleva a ese momento. */
export function Historial({ partido, eventos, paradas, tipos, puedeEditar, onIr, onCambio }: {
  partido: string; eventos: Evento[]; paradas: Parada[]; tipos: TipoEvento[]; puedeEditar: boolean; onIr: (t: number) => void; onCambio: () => Promise<unknown>;
}) {
  const [editando, setEditando] = useState<Evento | null>(null);
  const [borrando, setBorrando] = useState<Fila | null>(null);
  const filas: Fila[] = [
    ...eventos.map((e) => ({ clase: "tag", t: e.t, e }) as const),
    ...paradas.map((p) => ({ clase: "parada", t: p.inicio, p }) as const),
  ].sort((a, b) => b.t - a.t);
  const nombre = (f: Fila) => (f.clase === "tag" ? f.e.tipo : JUEGO_DETENIDO);

  return (
    <section className="historial" aria-label="Eventos del partido">
      <h2>Eventos <span className="num">{filas.length}</span></h2>
      {!filas.length && <Vacio>{puedeEditar ? "Todavía no hay. Tocá un botón mientras mirás el video y el momento queda guardado acá." : "Nadie tagueó este partido todavía."}</Vacio>}
      <ul>
        {filas.map((f) => {
          const autor = (f.clase === "tag" ? f.e.autor : f.p.autor) ?? "sin dato";
          return (
            <li key={`${f.clase}${f.clase === "tag" ? f.e.id : f.p.id}`}>
              <button type="button" className="ir" title={`Tagueado por ${autor}`} onClick={() => onIr(f.clase === "tag" ? f.e.inicio : f.p.inicio)}>
                <span className="num">{mmss(f.t)}</span>
                <Escudo equipo={f.clase === "tag" ? f.e.equipo : null} />
                <span>{nombre(f)}{f.clase === "tag" && f.e.equipo && <span className="oculto">, {EQUIPOS[f.e.equipo]}</span>}
                  {f.clase === "parada" && <small className="num">{f.p.fin === null ? " sigue" : ` ${Math.round(f.p.fin - f.p.inicio)} s`}</small>}</span>
              </button>
              {puedeEditar && <span className="acciones">
                {f.clase === "tag" && <button type="button" aria-label={`Editar ${nombre(f)}, ${mmss(f.t)}`} onClick={() => setEditando(f.e)}>Editar</button>}
                <button type="button" aria-label={`Borrar ${nombre(f)}, ${mmss(f.t)}`} onClick={() => setBorrando(f)}>Borrar</button>
              </span>}
            </li>
          );
        })}
      </ul>
      {editando && <EditarTag partido={partido} evento={editando} tipos={tipos} onCerrar={() => setEditando(null)} onCambio={onCambio} />}
      {borrando && (
        <Confirmar titulo={`Borrar ${nombre(borrando)}`} accion="Borrar" onCerrar={() => setBorrando(null)}
                   onConfirmar={async () => {
                     await pedir(`${rutaPartido(partido)}/${borrando.clase === "tag" ? `eventos/${borrando.e.id}` : `paradas/${borrando.p.id}`}`, "DELETE");
                     await onCambio();
                   }}>
          Se borra el momento de {mmss(borrando.t)}. No se puede deshacer.
        </Confirmar>
      )}
    </section>
  );
}

export function Confirmar({ titulo, accion, children, onConfirmar, onCerrar }: {
  titulo: string; accion: string; children: React.ReactNode; onConfirmar: () => Promise<unknown>; onCerrar: () => void;
}) {
  const [ocupado, setOcupado] = useState(false), [error, setError] = useState<string | null>(null);
  const confirmar = async () => {
    setOcupado(true);
    try { await onConfirmar(); onCerrar(); } catch (e) { setError(mensajeDe(e)); setOcupado(false); }
  };
  return (
    <Dialogo titulo={titulo} onCerrar={onCerrar}>
      <p>{children}</p>
      {error && <Aviso texto={error} />}
      <div className="pie"><button type="button" onClick={onCerrar}>Cancelar</button><button type="button" className="principal" disabled={ocupado} onClick={confirmar}>{accion}</button></div>
    </Dialogo>
  );
}

/** "12:40" o "760" → segundos; null si no se entiende. */
function segundos(texto: string): number | null {
  const m = /^(?:(\d{1,3}):)?(\d{1,5}(?:[.,]\d+)?)$/.exec(texto.trim());
  if (!m || (m[1] !== undefined && Number(m[2]!.replace(",", ".")) >= 60)) return null;
  return Number(m[1] ?? 0) * 60 + Number(m[2]!.replace(",", "."));
}

function EditarTag({ partido, evento, tipos, onCerrar, onCambio }: {
  partido: string; evento: Evento; tipos: TipoEvento[]; onCerrar: () => void; onCambio: () => Promise<unknown>;
}) {
  const [error, setError] = useState<string | null>(null), [ocupado, setOcupado] = useState(false);
  const nombres = [...new Set([...tipos.map((t) => t.nombre), evento.tipo])];
  const guardar = async (f: FormData) => {
    const texto = String(f.get("t"));
    // Sin tocar el minuto, se conserva el instante exacto (mm:ss pierde los decimales).
    const t = texto === mmss(evento.t) ? evento.t : segundos(texto);
    if (t === null) return setError("Escribí el momento como minutos y segundos, por ejemplo 12:40.");
    setOcupado(true);
    try {
      await pedir(`${rutaPartido(partido)}/eventos/${evento.id}`, "PUT", { tipo: f.get("tipo"), equipo: f.get("equipo"), t });
      await onCambio();
      onCerrar();
    } catch (e) { setError(mensajeDe(e)); setOcupado(false); }
  };
  return (
    <Dialogo titulo="Editar evento" onCerrar={onCerrar}>
      <form onSubmit={(e) => { e.preventDefault(); void guardar(new FormData(e.currentTarget)); }}>
        <label>Tipo<select name="tipo" defaultValue={evento.tipo}>{nombres.map((n) => <option key={n}>{n}</option>)}</select></label>
        <label>Equipo<select name="equipo" defaultValue={evento.equipo ?? "home"}>{LOS_DOS.map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select></label>
        <label>Momento<input name="t" className="num" defaultValue={mmss(evento.t)} inputMode="numeric" /></label>
        {error && <Aviso texto={error} />}
        <div className="pie"><button type="button" onClick={onCerrar}>Cancelar</button><button className="principal" disabled={ocupado}>Guardar</button></div>
      </form>
    </Dialogo>
  );
}
