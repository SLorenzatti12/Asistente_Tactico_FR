import { Activity, useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { pedir, rutaPartido, sesionVencida, useDatos, type Partido, type Posiciones, type Usuario } from "./api/cliente";
import { Aviso, Cargando, Opciones, Vacio } from "./componentes/basicos";
import { Clips } from "./vistas/Clips";
import { Ingreso } from "./vistas/Ingreso";
import { Mesa, type Salto } from "./vistas/Mesa";

const VISTAS = { mesa: "Mesa táctica", clips: "Clips" };
type Vista = keyof typeof VISTAS;

/** La vista y el partido van en la dirección (#/mesa/<partido>): recargar o volver atrás no pierde el lugar. */
function leerRuta(): { vista: Vista; partido: string | null } {
  const [, v, p] = location.hash.split("/");
  let partido: string | null = null;
  try { partido = p ? decodeURIComponent(p) : null; } catch { /* dirección escrita a mano */ }
  return { vista: v && v in VISTAS ? (v as Vista) : "mesa", partido };
}
const ir = (vista: Vista, partido: string) => { location.hash = `/${vista}/${encodeURIComponent(partido)}`; };

export function App() {
  const [usuario, setUsuario] = useState<Usuario | null | undefined>(undefined);
  const [motivo, setMotivo] = useState<string | null>(null);
  useEffect(() => {
    pedir<Usuario>("/sesion").then(setUsuario, () => setUsuario(null));
    const salir = () => { setMotivo("La sesión se cerró. Ingresá de nuevo para seguir."); setUsuario(null); };
    sesionVencida.addEventListener("vencida", salir);
    return () => sesionVencida.removeEventListener("vencida", salir);
  }, []);
  if (usuario === undefined) return <Cargando que="Veta Analytics" />;
  if (usuario === null) return <Ingreso motivo={motivo} onIngreso={(u) => { setMotivo(null); setUsuario(u); }} />;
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
  const alturas = useRef<Partial<Record<Vista, number>>>({}), antes = useRef(ruta.vista);
  useEffect(() => {
    const cambiar = () => { alturas.current[antes.current] = scrollY; setRuta(leerRuta()); };
    addEventListener("hashchange", cambiar);
    return () => removeEventListener("hashchange", cambiar);
  }, []);
  useEffect(() => {
    if (antes.current === ruta.vista) return;
    antes.current = ruta.vista;
    scrollTo(0, alturas.current[ruta.vista] ?? 0);
  }, [ruta.vista]);

  const partidos = useDatos<Partido[]>("/partidos");
  const partido = partidos.datos?.find((p) => p.tiempos.some((t) => t.match_name === ruta.partido)) ?? partidos.datos?.[0];
  const tiempo = partido?.tiempos.find((t) => t.match_name === ruta.partido) ?? partido?.tiempos[0];
  const nombre = tiempo?.match_name ?? null;
  const posiciones = useDatos<Posiciones>(nombre && `${rutaPartido(nombre)}/posiciones`);
  const [salto] = useState<Salto | null>(null);
  const salir = useCallback(() => { void pedir("/sesion", "DELETE").finally(() => onUsuario(null)); }, [onUsuario]);

  const contenido: Record<Vista, () => ReactNode> = {
    mesa: () => <Mesa partido={nombre!} posiciones={posiciones.datos!} tieneVideo={tiempo!.tiene_video} salto={salto} puedeTaguear={usuario.permisos.includes("taguear")} volver={null} />,
    clips: () => <Clips partido={nombre!} posiciones={posiciones.datos!} tieneVideo={tiempo!.tiene_video} />,
  };

  return (
    <>
      <header className="encabezado">
        <span className="marca"><img src="/icono.svg" alt="" />Veta</span>
        {partido && nombre && (
          <div className="partido">
            <select aria-label="Partido" value={partido.nombre} onChange={(e) => ir(ruta.vista, partidos.datos!.find((p) => p.nombre === e.target.value)!.tiempos[0]!.match_name)}>
              {partidos.datos!.map((p) => <option key={p.nombre}>{p.nombre}</option>)}
            </select>
            {tiempo?.tiempo && <Opciones nombre="Tiempo" valor={nombre} onCambio={(n) => ir(ruta.vista, n)}
              opciones={partido.tiempos.map((t) => [t.match_name, t.tiempo === 1 ? "1.er tiempo" : "2.º tiempo"] as const)} />}
          </div>
        )}
        {nombre && <nav aria-label="Vistas">
          {(Object.keys(VISTAS) as Vista[]).map((v) => <a key={v} href={`#/${v}/${encodeURIComponent(nombre)}`} aria-current={ruta.vista === v ? "page" : undefined}>{VISTAS[v]}</a>)}
        </nav>}
        <button type="button" className="usuario" popoverTarget="menu-usuario">{usuario.nombre}</button>
        <div id="menu-usuario" popover="auto"><button type="button" onClick={salir}>Salir</button></div>
      </header>
      {partidos.error ? <main className="hoja"><Aviso texto={partidos.error} reintentar={partidos.recargar} /></main>
        : partidos.cargando ? <Cargando que="los partidos" />
        : !nombre ? <main className="hoja"><h1>Todavía no hay partidos</h1><Vacio>Cuando quien procesa los videos termine el primero, aparece acá.</Vacio></main>
        : posiciones.error ? <main className="hoja"><Aviso texto={posiciones.error} reintentar={posiciones.recargar} /></main>
        : !posiciones.datos ? <Cargando que="el partido" />
        : <Vistas key={nombre} actual={ruta.vista} contenido={contenido} />}
    </>
  );
}

/** Una vista visitada queda montada y escondida: al volver están sus filtros y el video donde se dejó. */
function Vistas({ actual, contenido }: { actual: Vista; contenido: Record<Vista, () => ReactNode> }) {
  const [visitadas, setVisitadas] = useState<Vista[]>([actual]);
  if (!visitadas.includes(actual)) setVisitadas([...visitadas, actual]);
  return visitadas.map((v) => <Activity key={v} mode={v === actual ? "visible" : "hidden"}>{contenido[v]()}</Activity>);
}
