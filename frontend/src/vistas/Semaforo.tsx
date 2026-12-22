import { useEffect, useRef, useState } from "react";
import { mensajeDe, pedir, rutaPartido, useDatos, type EquipoClub, type FilaSemaforo, type Importados, type JugadorPlantel, type Semaforo as Datos, type Usuario } from "../api/cliente";
import { Aviso, Cargando, Confirmar, Formulario, Pestanas, Vacio } from "../componentes/basicos";
import { cuantos, fecha } from "../lib/formato";

type Funcion = "dt" | "ayudante" | "coordinador";
type Valor = "bajo" | "regular" | "destacado";
export const FUNCIONES: Record<Funcion, string> = { dt: "DT", ayudante: "Ayudante de campo", coordinador: "Coordinador" };
const COLUMNAS = Object.keys(FUNCIONES) as Funcion[];
const VALORES = [["bajo", "Bajo"], ["regular", "Regular"], ["destacado", "Destacado"]] as const;
const nombreValor = (v: string) => VALORES.find(([k]) => k === v)?.[1] ?? v;

export function Semaforo({ partido, usuario }: { partido: string; usuario: Usuario }) {
  const datos = useDatos<Datos>(`${rutaPartido(partido)}/semaforo`), equipos = useDatos<EquipoClub[]>("/equipos");
  const [parte, setParte] = useState<"planilla" | "plantel">("planilla");
  const error = datos.error ?? equipos.error, recargar = () => Promise.all([datos.recargar(), equipos.recargar()]);
  return (
    <main className="hoja semaforo">
      <header className="presentacion"><h1>Semáforo</h1>
        <Pestanas nombre="Semáforo" opciones={[["planilla", "Planilla del partido"], ["plantel", "Plantel"]] as const} valor={parte} onCambio={setParte} /></header>
      {error && <Aviso texto={error} reintentar={() => void recargar()} />}
      {!datos.datos || !equipos.datos ? !error && <Cargando que="la planilla" />
        : parte === "planilla" ? <Planilla d={datos.datos} equipos={equipos.datos} base={rutaPartido(partido)} usuario={usuario} onCambio={recargar} onPlantel={() => setParte("plantel")} />
        : <Plantel equipos={equipos.datos} inicial={datos.datos.equipo?.id ?? equipos.datos[0]?.id ?? null} puedeEditar={usuario.permisos.includes("gestionar_plantel")} onCambio={recargar} />}
    </main>
  );
}

function Planilla({ d, equipos, base, usuario, onCambio, onPlantel }: { d: Datos; equipos: EquipoClub[]; base: string; usuario: Usuario; onCambio: () => Promise<unknown>; onPlantel: () => void }) {
  const califica = usuario.permisos.includes("calificar_semaforo"), mia = califica ? (usuario.funcion as Funcion | null) : null;
  const [estado, setEstado] = useState<{ texto: string; error: boolean } | null>(null), cola = useRef(Promise.resolve());
  const guardar = (ruta: string, cuerpo: object, texto: string) => {
    cola.current = cola.current.then(async () => {
      try { await pedir(`${base}/${ruta}`, "PUT", cuerpo); setEstado({ texto, error: false }); }
      catch (e) { setEstado({ texto: `No se guardó. ${mensajeDe(e)}`, error: true }); }
      await onCambio();
    });
  };
  const cargados = (c: Funcion | "minutos") => d.jugadores.filter((j) => j[c]).length;
  return (
    <>
      <div className="barra">
        <p><strong>{d.partido}</strong>{d.dos_tiempos && <small> una sola planilla para los dos tiempos</small>}</p>
        {usuario.permisos.includes("gestionar_partido") && equipos.length > 0
          ? <label className="en-linea">Equipo que jugó
              <select value={d.equipo?.id ?? ""} onChange={(e) => guardar("equipo", { equipo_id: Number(e.target.value) }, "Equipo guardado")}>
                {!d.equipo && <option value="" disabled>Elegí uno</option>}
                {equipos.map((e) => <option key={e.id} value={e.id}>{e.nombre}</option>)}
              </select></label>
          : d.equipo && <p>{d.equipo.nombre}</p>}
        <p className={`mensaje ${estado?.error ? "error" : ""}`} role="status">{estado?.texto}</p>
      </div>
      {!d.equipo ? <Vacio>Falta decir qué equipo del club jugó este partido. {!equipos.length && "Primero hay que crear el equipo y cargar su plantel. "}<button type="button" className="enlace" onClick={onPlantel}>Ir al plantel</button></Vacio>
        : !d.jugadores.length ? <Vacio>{d.equipo.nombre} todavía no tiene jugadores cargados. <button type="button" className="enlace" onClick={onPlantel}>Ir al plantel</button></Vacio>
        : <>
          <p className="nota">{mia ? `Completás los minutos y la columna ${FUNCIONES[mia]}. Cada cambio se guarda solo.`
            : califica ? "Completás los minutos. Para valorar, quien administra el sistema te tiene que asignar una función: DT, ayudante de campo o coordinador."
            : "Podés ver la planilla. La completa el cuerpo técnico."}</p>
          <div className="tabla-ancha">
            <table className="tabla planilla">
              <thead><tr><th scope="col">Jugador</th>
                <th scope="col">Minutos <small className="num">{cargados("minutos")} de {d.jugadores.length}</small></th>
                {COLUMNAS.map((f) => <th key={f} scope="col">{FUNCIONES[f]} <small className="num">{cargados(f)} de {d.jugadores.length}</small></th>)}</tr></thead>
              <tbody>{d.jugadores.map((j) => (
                <tr key={j.id}>
                  <th scope="row">{j.apellido}{j.nombre && `, ${j.nombre}`}{j.dorsal !== null && <small className="num"> {j.dorsal}</small>}</th>
                  <td>{califica ? <Minutos j={j} onGuardar={(m) => guardar(`semaforo/${j.id}/minutos`, { minutos: m }, `Minutos de ${j.apellido} guardados`)} />
                    : <span className="num">{j.minutos?.valor ?? "–"}</span>}</td>
                  {COLUMNAS.map((f) => <td key={f}>{f === mia
                    ? <Luces nombre={j.apellido} valor={j[f]?.valor ?? null} onCambio={(v) => guardar(`semaforo/${j.id}/valoracion`, { valor: v }, `Valoración de ${j.apellido} guardada`)} />
                    : j[f] ? <span className={`luz ${j[f].valor}`} title={`${j[f].autor ?? "sin dato"}, ${fecha(j[f].fecha)}`}>{nombreValor(j[f].valor)}</span> : <span className="nota">–</span>}</td>)}
                </tr>
              ))}</tbody>
            </table>
          </div>
          <details>
            <summary>Historial de cambios</summary>
            <div className="detalle">{!d.historial.length ? <Vacio>Todavía no se cargó nada.</Vacio> : <ul className="puntos">{d.historial.map((h, i) => (
              <li key={i}><span className="num">{fecha(h.fecha)}</span> {h.autor ?? "sin dato"}: {h.jugador}, {h.que === "minutos" ? "minutos" : FUNCIONES[h.que]}, {h.valor === null ? "borrado" : h.que === "minutos" ? h.valor : nombreValor(h.valor).toLowerCase()}</li>
            ))}</ul>}</div>
          </details>
        </>}
    </>
  );
}

function Minutos({ j, onGuardar }: { j: FilaSemaforo; onGuardar: (m: number | null) => void }) {
  const guardado = j.minutos?.valor?.toString() ?? "", [texto, setTexto] = useState(guardado);
  useEffect(() => setTexto(guardado), [guardado]);
  const guardar = (campo: HTMLInputElement) => { if (campo.value !== guardado && campo.reportValidity()) onGuardar(campo.value === "" ? null : Number(campo.value)); };
  return <input type="number" className="minutos num" min={0} max={130} step={1} aria-label={`Minutos de ${j.apellido}`} title={j.minutos ? `${j.minutos.autor ?? "sin dato"}, ${fecha(j.minutos.fecha)}` : undefined}
                value={texto} onChange={(e) => setTexto(e.target.value)} onBlur={(e) => guardar(e.currentTarget)} onKeyDown={(e) => { if (e.key === "Enter") guardar(e.currentTarget); }} />;
}

/** Tocar la elegida la borra. */
function Luces({ nombre, valor, onCambio }: { nombre: string; valor: Valor | null; onCambio: (v: Valor | null) => void }) {
  return (
    <div className="luces" role="group" aria-label={`Valoración de ${nombre}`}>
      {VALORES.map(([v, texto]) => <button key={v} type="button" className={`luz ${v}`} aria-pressed={v === valor} onClick={() => onCambio(v === valor ? null : v)}>{texto}</button>)}
    </div>
  );
}

// ── Plantel ───────────────────────────────────────────
function Plantel({ equipos, inicial, puedeEditar, onCambio }: { equipos: EquipoClub[]; inicial: number | null; puedeEditar: boolean; onCambio: () => Promise<unknown> }) {
  const [elegido, setElegido] = useState(inicial), [ventana, setVentana] = useState<"equipo" | "nuevo" | { cambiar: JugadorPlantel } | { sacar: JugadorPlantel } | null>(null);
  const [mensaje, setMensaje] = useState<{ texto: string; error: boolean; detalle?: string[] } | null>(null), archivo = useRef<HTMLInputElement>(null);
  const id = elegido ?? equipos[0]?.id ?? null, ruta = `/equipos/${id}/plantel`;
  const plantel = useDatos<JugadorPlantel[]>(id === null ? null : ruta);
  const recargar = () => Promise.all([plantel.recargar(), onCambio()]);
  const importar = async (f: File) => {
    setMensaje(null);
    try {
      const r = await pedir<Importados>(`${ruta}/csv`, "POST", { contenido: leerTexto(await f.arrayBuffer()) });
      setMensaje({ texto: `${cuantos(r.agregados, "jugador agregado", "jugadores agregados")}${r.repetidos ? `, ${r.repetidos} ya estaban` : ""}.`, error: r.errores.length > 0, detalle: r.errores });
      await recargar();
    } catch (e) { setMensaje({ texto: `No se importó. ${mensajeDe(e)}`, error: true }); }
  };
  const datosDe = (f: FormData) => ({ apellido: String(f.get("apellido")).trim(), nombre: String(f.get("nombre")).trim(), dorsal: f.get("dorsal") === "" ? null : Number(f.get("dorsal")) });
  const cambiar = ventana && typeof ventana === "object" && "cambiar" in ventana ? ventana.cambiar : null;
  const sacar = ventana && typeof ventana === "object" && "sacar" in ventana ? ventana.sacar : null;
  return (
    <>
      <div className="barra">
        {equipos.length > 0 && <label className="en-linea">Equipo<select value={id ?? ""} onChange={(e) => { setElegido(Number(e.target.value)); setMensaje(null); }}>{equipos.map((e) => <option key={e.id} value={e.id}>{e.nombre}</option>)}</select></label>}
        {puedeEditar && <button type="button" onClick={() => setVentana("equipo")}>Crear equipo</button>}
      </div>
      {id === null ? <Vacio>Todavía no hay equipos. {puedeEditar ? "Creá el primero, por ejemplo «Primera» o «Reserva»." : "Los crea quien arma los partidos."}</Vacio>
        : plantel.error ? <Aviso texto={plantel.error} reintentar={() => void plantel.recargar()} />
        : !plantel.datos ? <Cargando que="el plantel" />
        : <section className="plantel">
          <header className="clips-titulo"><h2>{cuantos(plantel.datos.length, "jugador", "jugadores")}</h2>
            {puedeEditar && <span className="acciones">
              <button type="button" onClick={() => archivo.current!.click()}>Importar una planilla</button>
              <button type="button" className="principal" onClick={() => setVentana("nuevo")}>Agregar jugador</button>
              <input ref={archivo} type="file" accept=".csv,text/csv" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void importar(f); }} />
            </span>}
          </header>
          {mensaje && <div role="status" className={mensaje.error ? "aviso" : "nota"}><p>{mensaje.texto}</p>{mensaje.detalle && mensaje.detalle.length > 0 && <ul className="puntos">{mensaje.detalle.map((m) => <li key={m}>{m}</li>)}</ul>}</div>}
          {!plantel.datos.length ? <Vacio>Se carga una vez y sirve para todos los partidos del equipo.</Vacio> : (
            <table className="tabla"><thead><tr><th scope="col">Jugador</th><th scope="col" className="der">Dorsal</th>{puedeEditar && <th><span className="oculto">Acciones</span></th>}</tr></thead>
              <tbody>{plantel.datos.map((j) => (
                <tr key={j.id}><th scope="row">{j.apellido}{j.nombre && `, ${j.nombre}`}</th><td className="num der">{j.dorsal ?? "–"}</td>
                  {puedeEditar && <td className="der"><span className="acciones"><button type="button" aria-label={`Corregir a ${j.apellido}`} onClick={() => setVentana({ cambiar: j })}>Corregir</button><button type="button" aria-label={`Sacar a ${j.apellido}`} onClick={() => setVentana({ sacar: j })}>Sacar</button></span></td>}</tr>
              ))}</tbody></table>
          )}
          {puedeEditar && <p className="nota">Para importar: en Excel, Archivo, Guardar como, CSV. Tiene que tener las columnas apellido y nombre; dorsal es opcional. Agrega a los que faltan y no borra a nadie.</p>}
        </section>}
      {ventana === "equipo" && <Formulario titulo="Crear equipo" accion="Crear" onCerrar={() => setVentana(null)} onEnviar={async (f) => {
        const e = await pedir<EquipoClub>("/equipos", "POST", { nombre: String(f.get("nombre")).trim() });
        await onCambio();
        setElegido(e.id);
      }}><label>Nombre<input name="nombre" placeholder="Primera, Reserva…" maxLength={80} required autoFocus /></label></Formulario>}
      {(ventana === "nuevo" || cambiar) && <Formulario titulo={cambiar ? "Corregir jugador" : "Agregar jugador"} accion={cambiar ? "Guardar" : "Agregar"} onCerrar={() => setVentana(null)} onEnviar={async (f) => {
        await pedir(cambiar ? `${ruta}/${cambiar.id}` : ruta, cambiar ? "PUT" : "POST", datosDe(f));
        await recargar();
      }}>
        <label>Apellido<input name="apellido" defaultValue={cambiar?.apellido} maxLength={60} required autoFocus /></label>
        <label>Nombre<input name="nombre" defaultValue={cambiar?.nombre} maxLength={60} /></label>
        <label>Dorsal (opcional)<input name="dorsal" type="number" min={0} max={99} defaultValue={cambiar?.dorsal ?? ""} /></label>
      </Formulario>}
      {sacar && <Confirmar titulo={`Sacar a ${sacar.apellido}`} accion="Sacar" onCerrar={() => setVentana(null)} onConfirmar={async () => { await pedir(`${ruta}/${sacar.id}`, "DELETE"); await recargar(); }}>
        Deja de aparecer en el plantel y en las planillas. Lo que ya se cargó queda en el historial.
      </Confirmar>}
    </>
  );
}

/** Excel en Windows guarda los CSV con otra codificación: sin esto, se rompen las tildes. */
function leerTexto(b: ArrayBuffer): string {
  try { return new TextDecoder("utf-8", { fatal: true }).decode(b); } catch { return new TextDecoder("windows-1252").decode(b); }
}
