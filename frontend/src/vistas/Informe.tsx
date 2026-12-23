import { useState } from "react";
import { rutaPartido, useDatos, type InformeTiempo, type Partido } from "../api/cliente";
import { Aviso, Cargando, Escudo } from "../componentes/basicos";
import { HojaInforme } from "../componentes/HojaInforme";
import { bajarInforme } from "../componentes/InformeSuelto";
import { EQUIPOS } from "../lib/formato";
import type { Borrador } from "../lib/informe";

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

/** Un borrador armado con reglas fijas: cada dato sale de una medición o de algo que cargó una persona, y dice dónde verlo. */
export function Informe({ partido, usuario, irA }: { partido: Partido; usuario: string; irA: (t: number, tracks: number[], enTiempo: string) => void }) {
  const datos = useDatos<InformeTiempo[]>(`${rutaPartido(partido.tiempos[0]!.match_name)}/informe`);
  const [borrador, cambiar] = useBorrador(`informe ${usuario} ${partido.nombre}`);
  const [bajada, setBajada] = useState<"nada" | "armando" | "error">("nada");
  if (datos.error) return <main className="hoja"><Aviso texto={datos.error} reintentar={datos.recargar} /></main>;
  if (!datos.datos) return <main className="hoja"><Cargando que="el informe" /></main>;

  const hoja = { nombre: partido.nombre, tiempos: datos.datos, borrador };
  const bajar = async () => {
    setBajada("armando");
    try { await bajarInforme(hoja); setBajada("nada"); } catch { setBajada("error"); }
  };
  return (
    <HojaInforme {...hoja} edicion={{ cambiar, irA }}>
      <div className="no-imprimir armado">
        <div>
          <p>Un borrador con lo que midió el sistema y lo que cargó el cuerpo técnico. Revisalo contra el video, destildá lo que no sirva y escribí las conclusiones antes de compartirlo.</p>
          <div className="acciones">
            <button type="button" className="principal" disabled={bajada === "armando"} onClick={() => void bajar()}>Bajar para compartir</button>
            <button type="button" onClick={() => print()}>Imprimir o guardar en PDF</button>
          </div>
          <p className="nota">Se baja un archivo que se abre en cualquier navegador, sin el sistema y sin internet, con las jugadas animadas. Lleva solo lo que está tildado.</p>
          {bajada === "error" && <Aviso texto="No se pudo armar el archivo. Probá de nuevo." />}
        </div>
        <div>
          <fieldset>
            <legend>Cómo se llama cada equipo</legend>
            {(["home", "away"] as const).map((e) => <label key={e}><span><Escudo equipo={e} /> {e === "home" ? "El de camiseta más clara" : "El otro"}</span>
              <input value={borrador.nombres?.[e] ?? ""} maxLength={30} placeholder={EQUIPOS[e]} onChange={(x) => cambiar({ nombres: { ...borrador.nombres, [e]: x.target.value } })} /></label>)}
          </fieldset>
          <label>Conclusiones del cuerpo técnico
            <textarea rows={3} value={borrador.conclusiones} onChange={(e) => cambiar({ conclusiones: e.target.value })} /></label>
          <p className="nota">Los nombres y las conclusiones quedan guardados en este navegador, no en el sistema.</p>
        </div>
      </div>
    </HojaInforme>
  );
}
