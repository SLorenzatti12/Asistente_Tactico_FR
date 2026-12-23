import { Activity, useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { pedir, rutaPartido, sesionVencida, useDatos, type Partido, type Posiciones, type Usuario } from "./api/cliente";
import { Aviso, Cargando, Marca, Opciones, Vacio } from "./componentes/basicos";
import { conTransicion } from "./componentes/movimiento";
import { TIEMPOS } from "./lib/formato";
import { Cargar } from "./vistas/Cargar";
import { Clips } from "./vistas/Clips";
import { Informe } from "./vistas/Informe";
import { Ingreso } from "./vistas/Ingreso";
import { Jugadores } from "./vistas/Jugadores";
import { Mesa, type Salto } from "./vistas/Mesa";
import { Patrones } from "./vistas/Patrones";
import { Semaforo } from "./vistas/Semaforo";
import { CambiarContrasena, Usuarios } from "./vistas/Usuarios";

const VISTAS = { mesa: "Mesa táctica", clips: "Clips", patrones: "Patrones", jugadores: "Jugadores", semaforo: "Semáforo", informe: "Informe" };
type Vista = keyof typeof VISTAS;
type VistaDelTiempo = Exclude<Vista, "informe">;   // el informe es del partido entero
type Aparte = "usuarios" | "cargar";   // no son de un partido: se abren desde el menú
type Lugar = Vista | Aparte;
const PERMISO: Record<Aparte, string> = { usuarios: "administrar_usuarios", cargar: "gestionar_partido" };
const esAparte = (v: string): v is Aparte => v in PERMISO;
const ORDEN: Lugar[] = [...(Object.keys(VISTAS) as Vista[]), "cargar", "usuarios"];   // de qué lado llega cada una

/** La vista y el partido van en la dirección (#/mesa/<partido>): recargar o volver atrás no pierde el lugar. */
function leerRuta(): { vista: Lugar; partido: string | null } {
  const [, v, p] = location.hash.split("/");
  let partido: string | null = null;
  try { partido = p ? decodeURIComponent(p) : null; } catch { /* dirección escrita a mano */ }
  return { vista: v && (v in VISTAS || esAparte(v)) ? (v as Lugar) : "mesa", partido };
}
type SaltoDesde = Salto & { partido: string; desde: { vista: Vista; partido: string } };
const ir = (vista: Lugar, partido: string) => { location.hash = `/${vista}/${encodeURIComponent(partido)}`; };

export function App() {
  const [usuario, setUsuario] = useState<Usuario | null | undefined>(undefined);
  const [motivo, setMotivo] = useState<string | null>(null);
  useEffect(() => {
    pedir<Usuario>("/sesion").then(setUsuario, () => setUsuario(null));
    const salir = () => conTransicion("entrar", () => { setMotivo("La sesión se cerró. Ingresá de nuevo para seguir."); setUsuario(null); });
    sesionVencida.addEventListener("vencida", salir);
    return () => sesionVencida.removeEventListener("vencida", salir);
  }, []);
  if (usuario === undefined) return <Cargando que="Veta Analytics" />;
  if (usuario === null) return <Ingreso motivo={motivo} onIngreso={(u) => conTransicion("entrar", () => { setMotivo(null); setUsuario(u); })} />;
  return <Sistema usuario={usuario} onUsuario={setUsuario} />;
}

/** Avisa a la API mientras alguien usa el sistema o corre el video. Sin uso, la sesión vence y se vuelve al ingreso. */
function useActividad(onUsuario: (u: Usuario) => void): void {
  useEffect(() => {
    let ultima = Date.now();
    const usar = () => { ultima = Date.now(); };
    const eventos = ["pointerdown", "pointermove", "keydown", "wheel"] as const;
    eventos.forEach((e) => addEventListener(e, usar, { passive: true }));
    const id = setInterval(() => {
      if ([...document.querySelectorAll("video")].some((v) => !v.paused)) usar();
      const quieto = Date.now() - ultima;
      // Con 31 min sin uso la API ya la venció: preguntar lleva a la pantalla de ingreso.
      if (quieto < 60_000 || quieto > 31 * 60_000) pedir<Usuario>("/sesion").then(onUsuario, (e) => { if (e.estado === 401) sesionVencida.dispatchEvent(new Event("vencida")); });
    }, 60_000);
    return () => { clearInterval(id); eventos.forEach((e) => removeEventListener(e, usar)); };
  }, [onUsuario]);
}

function Sistema({ usuario, onUsuario }: { usuario: Usuario; onUsuario: (u: Usuario | null) => void }) {
  useActividad(onUsuario);
  const [ruta, setRuta] = useState(leerRuta);
  const alturas = useRef<Partial<Record<Lugar, number>>>({}), antes = useRef(ruta.vista);
  useEffect(() => {
    const cambiar = () => {
      const nueva = leerRuta();
      alturas.current[antes.current] = scrollY;
      conTransicion("vista", () => setRuta(nueva), ORDEN.indexOf(nueva.vista) - ORDEN.indexOf(antes.current));
    };
    addEventListener("hashchange", cambiar);
    return () => removeEventListener("hashchange", cambiar);
  }, []);
  useLayoutEffect(() => {   // antes de que se vea: si no, la vista nueva llega corrida
    if (antes.current === ruta.vista) return;
    antes.current = ruta.vista;
    scrollTo(0, alturas.current[ruta.vista] ?? 0);
  }, [ruta.vista]);

  const partidos = useDatos<Partido[]>("/partidos");
  const partido = partidos.datos?.find((p) => p.tiempos.some((t) => t.match_name === ruta.partido)) ?? partidos.datos?.[0];
  const tiempo = partido?.tiempos.find((t) => t.match_name === ruta.partido) ?? partido?.tiempos[0];
  const nombre = tiempo?.match_name ?? null;
  const posiciones = useDatos<Posiciones>(nombre && `${rutaPartido(nombre)}/posiciones`);
  const [cambiandoClave, setCambiandoClave] = useState(false);
  const salir = useCallback(() => { void pedir("/sesion", "DELETE").finally(() => conTransicion("entrar", () => onUsuario(null))); }, [onUsuario]);
  const permitido = (a: Aparte) => usuario.permisos.includes(PERMISO[a]);
  const aparte = esAparte(ruta.vista) && permitido(ruta.vista) ? ruta.vista : null, vista = esAparte(ruta.vista) ? "mesa" : ruta.vista;

  // Ver un momento lleva a la Mesa táctica de su tiempo, que ofrece volver a donde se estaba.
  const [salto, setSalto] = useState<SaltoDesde | null>(null);
  const irDesde = (desde: Vista) => (t: number, tracks: number[] = [], enTiempo = nombre!) => {
    setSalto({ id: performance.now(), t, tracks, partido: enTiempo, desde: { vista: desde, partido: nombre! } });
    ir("mesa", enTiempo);
  };
  const elegir = (n: string) => { setSalto(null); ir(vista, n); };
  const verInforme = vista === "informe" && !aparte;
  const [conInforme, setConInforme] = useState(verInforme);
  if (verInforme && !conInforme) setConInforme(true);

  return (
    <>
      <header className="encabezado">
        <span className="marca"><Marca /></span>
        {partido && nombre && (
          <div className="partido">
            <select aria-label="Partido" value={partido.nombre} onChange={(e) => elegir(partidos.datos!.find((p) => p.nombre === e.target.value)!.tiempos[0]!.match_name)}>
              {partidos.datos!.map((p) => <option key={p.nombre}>{p.nombre}</option>)}
            </select>
            {tiempo?.tiempo && !verInforme && <Opciones nombre="Tiempo" valor={nombre} onCambio={elegir}
              opciones={partido.tiempos.map((t) => [t.match_name, TIEMPOS[t.tiempo!]] as const)} />}
          </div>
        )}
        {nombre && <nav aria-label="Vistas">
          {(Object.keys(VISTAS) as Vista[]).map((v) => <a key={v} href={`#/${v}/${encodeURIComponent(nombre)}`} aria-current={!aparte && vista === v ? "page" : undefined}>{VISTAS[v]}{!aparte && vista === v && <i className="muesca" />}</a>)}
        </nav>}
        <button type="button" className="usuario" popoverTarget="menu-usuario">{usuario.nombre}</button>
        <div id="menu-usuario" popover="auto">
          {permitido("cargar") && <button type="button" popoverTarget="menu-usuario" onClick={() => ir("cargar", nombre ?? "")}>Cargar un partido</button>}
          {permitido("usuarios") && <button type="button" popoverTarget="menu-usuario" onClick={() => ir("usuarios", nombre ?? "")}>Usuarios</button>}
          <button type="button" popoverTarget="menu-usuario" onClick={() => setCambiandoClave(true)}>Cambiar mi contraseña</button>
          <button type="button" onClick={salir}>Salir</button>
        </div>
      </header>
      {cambiandoClave && <CambiarContrasena onCerrar={() => setCambiandoClave(false)} />}
      {conInforme && partido && <Activity key={`informe ${partido.nombre}`} mode={verInforme ? "visible" : "hidden"}>
        <Informe partido={partido} usuario={usuario.usuario} irA={irDesde("informe")} />
      </Activity>}
      {aparte === "usuarios" ? <Usuarios yo={usuario} />
        : aparte === "cargar" ? <Cargar onListo={partidos.recargar} abrir={(p) => ir("mesa", p)} />
        : partidos.error ? <main className="hoja"><Aviso texto={partidos.error} reintentar={partidos.recargar} /></main>
        : partidos.cargando ? <Cargando que="los partidos" />
        : !nombre ? <main className="hoja"><h1>Todavía no hay partidos</h1>{permitido("cargar") ? <div className="barra"><button type="button" className="principal" onClick={() => ir("cargar", "")}>Cargar un partido</button></div> : <Vacio>Cuando quien procesa los videos termine el primero, aparece acá.</Vacio>}</main>
        : verInforme && !posiciones.datos ? null
        : posiciones.error ? <main className="hoja"><Aviso texto={posiciones.error} reintentar={posiciones.recargar} /></main>
        : !posiciones.datos ? <Cargando que="el partido" />
        : <PartidoAbierto key={nombre} nombre={nombre} vista={vista} posiciones={posiciones.datos} tieneVideo={tiempo!.tiene_video} usuario={usuario}
            salto={salto?.partido === nombre ? salto : null} irDesde={irDesde} />}
    </>
  );
}

/** Una vista visitada queda montada y escondida: al volver están sus filtros y el video donde se dejó. */
function PartidoAbierto({ nombre, vista, posiciones, tieneVideo, usuario, salto, irDesde }: {
  nombre: string; vista: Vista; posiciones: Posiciones; tieneVideo: boolean; usuario: Usuario; salto: SaltoDesde | null; irDesde: (desde: Vista) => (t: number, tracks: number[]) => void;
}) {
  const [visitadas, setVisitadas] = useState<VistaDelTiempo[]>([]);
  if (vista !== "informe" && !visitadas.includes(vista)) setVisitadas([...visitadas, vista]);
  const volver = salto && { a: VISTAS[salto.desde.vista], ir: () => ir(salto.desde.vista, salto.desde.partido) };
  const puede = (p: string) => usuario.permisos.includes(p);
  const contenido: Record<VistaDelTiempo, () => ReactNode> = {
    mesa: () => <Mesa partido={nombre} posiciones={posiciones} tieneVideo={tieneVideo} salto={salto} puedeTaguear={puede("taguear")} volver={volver} />,
    clips: () => <Clips partido={nombre} posiciones={posiciones} tieneVideo={tieneVideo} />,
    patrones: () => <Patrones partido={nombre} duracion={posiciones.duracion} puedeRevisar={puede("revisar_patrones")} irA={irDesde("patrones")} />,
    jugadores: () => <Jugadores partido={nombre} posiciones={posiciones} irA={irDesde("jugadores")} />,
    semaforo: () => <Semaforo partido={nombre} usuario={usuario} />,
  };
  return visitadas.map((v) => <Activity key={v} mode={v === vista ? "visible" : "hidden"}>{contenido[v]()}</Activity>);
}
