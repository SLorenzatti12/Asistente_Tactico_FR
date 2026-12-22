import { useState } from "react";
import { pedir, useDatos, type Cuenta, type Registro, type Usuario } from "../api/cliente";
import { Aviso, Cargando, Formulario } from "../componentes/basicos";
import { fecha } from "../lib/formato";
import { FUNCIONES } from "./Semaforo";

const ROLES = {
  admin: ["Administrador", "Todo, incluidos los usuarios."],
  analyst: ["Analista", "Taguea, arma los partidos y el plantel, y opina sobre los momentos."],
  coach: ["Cuerpo técnico", "Carga los minutos, valora en la columna de su función y opina sobre los momentos."],
  viewer: ["Solo lectura", "Mira todo y no cambia nada."],
} as const;
type Rol = keyof typeof ROLES;

export function Usuarios({ yo }: { yo: Usuario }) {
  const cuentas = useDatos<Cuenta[]>("/usuarios"), registro = useDatos<Registro[]>("/registro");
  const [ventana, setVentana] = useState<"nuevo" | { editar: Cuenta } | { clave: Cuenta } | null>(null);
  const recargar = () => Promise.all([cuentas.recargar(), registro.recargar()]);
  const cerrar = () => setVentana(null);
  const error = cuentas.error ?? registro.error;
  return (
    <main className="hoja">
      <header className="presentacion"><h1>Usuarios</h1><p>Las cuentas son de esta computadora y funcionan sin internet.</p></header>
      {error && <Aviso texto={error} reintentar={() => void recargar()} />}
      {!cuentas.datos ? !error && <Cargando que="los usuarios" /> : <>
        <div className="barra"><button type="button" className="principal" onClick={() => setVentana("nuevo")}>Agregar usuario</button></div>
        <div className="tabla-ancha"><table className="tabla">
          <thead><tr><th scope="col">Nombre</th><th scope="col">Usuario</th><th scope="col">Rol</th><th scope="col">Función</th><th scope="col">Último ingreso</th><th><span className="oculto">Acciones</span></th></tr></thead>
          <tbody>{cuentas.datos.map((c) => (
            <tr key={c.id} className={c.activo ? undefined : "apagada"}>
              <th scope="row">{c.nombre}{!c.activo && <small> desactivado</small>}</th><td>{c.usuario}</td><td>{ROLES[c.rol][0]}</td><td>{c.funcion ? FUNCIONES[c.funcion] : "–"}</td><td className="num">{c.ultimo_ingreso ? fecha(c.ultimo_ingreso) : "nunca"}</td>
              <td className="der"><span className="acciones"><button type="button" aria-label={`Cambiar a ${c.nombre}`} onClick={() => setVentana({ editar: c })}>Cambiar</button><button type="button" aria-label={`Contraseña nueva para ${c.nombre}`} onClick={() => setVentana({ clave: c })}>Contraseña</button></span></td>
            </tr>
          ))}</tbody>
        </table></div>
        <details><summary>Qué puede hacer cada rol</summary><dl className="detalle">{(Object.keys(ROLES) as Rol[]).map((r) => <div key={r}><dt><strong>{ROLES[r][0]}</strong></dt><dd>{ROLES[r][1]}</dd></div>)}</dl></details>
        <details><summary>Registro de accesos y cambios</summary>
          <div className="detalle tabla-alta"><table className="tabla">
            <thead><tr><th scope="col">Fecha</th><th scope="col">Quién</th><th scope="col">Qué hizo</th><th scope="col">Sobre</th><th scope="col">Detalle</th></tr></thead>
            <tbody>{registro.datos?.map((r, i) => <tr key={i}><td className="num">{fecha(r.fecha)}</td><td>{r.autor}</td><td>{r.accion}</td><td>{r.sobre}</td><td><small>{r.detalle}</small></td></tr>)}</tbody>
          </table></div>
        </details>
      </>}
      {ventana === "nuevo" && <Formulario titulo="Agregar usuario" accion="Agregar" onCerrar={cerrar} onEnviar={async (f) => {
        await pedir("/usuarios", "POST", { usuario: f.get("usuario"), nombre: f.get("nombre"), rol: f.get("rol"), funcion: f.get("funcion") || null, contrasena: repetida(f) });
        await recargar();
      }}>
        <label>Nombre y apellido<input name="nombre" maxLength={100} required autoFocus /></label>
        <label>Usuario, para ingresar<input name="usuario" maxLength={100} autoCapitalize="none" autoComplete="off" required /></label>
        <RolYFuncion rol="analyst" funcion={null} />
        <DosContrasenas />
      </Formulario>}
      {ventana && typeof ventana === "object" && "editar" in ventana && <Formulario titulo={`Cambiar a ${ventana.editar.nombre}`} accion="Guardar" onCerrar={cerrar} onEnviar={async (f) => {
        const c = ventana.editar;
        await pedir(`/usuarios/${c.id}`, "PUT", { rol: f.get("rol") ?? c.rol, funcion: f.get("funcion") || null, activo: c.usuario === yo.usuario || f.get("activo") === "on" });
        await recargar();
      }}>
        <RolYFuncion rol={ventana.editar.rol} funcion={ventana.editar.funcion} fijo={ventana.editar.usuario === yo.usuario} />
        {ventana.editar.usuario === yo.usuario ? <small>No podés cambiar tu propio rol ni desactivarte.</small>
          : <label className="en-linea"><input type="checkbox" name="activo" defaultChecked={ventana.editar.activo} />Puede ingresar</label>}
      </Formulario>}
      {ventana && typeof ventana === "object" && "clave" in ventana && <Formulario titulo={`Contraseña nueva para ${ventana.clave.nombre}`} accion="Guardar" onCerrar={cerrar} onEnviar={async (f) => {
        await pedir(`/usuarios/${ventana.clave.id}/contrasena`, "PUT", { contrasena: repetida(f) });
        await recargar();
      }}><p className="nota">Para cuando se la olvidó. Si tenía el sistema abierto, se le cierra.</p><DosContrasenas /></Formulario>}
    </main>
  );
}

function RolYFuncion({ rol: inicial, funcion, fijo }: { rol: Rol; funcion: Cuenta["funcion"]; fijo?: boolean }) {
  const [rol, setRol] = useState<Rol>(inicial);
  return <>
    <label>Rol<select name="rol" value={rol} disabled={fijo} onChange={(e) => setRol(e.target.value as Rol)}>{(Object.keys(ROLES) as Rol[]).map((r) => <option key={r} value={r}>{ROLES[r][0]}</option>)}</select><small>{ROLES[rol][1]}</small></label>
    <label>Función en el cuerpo técnico<select name="funcion" defaultValue={funcion ?? ""}><option value="">Ninguna</option>{Object.entries(FUNCIONES).map(([v, n]) => <option key={v} value={v}>{n}</option>)}</select><small>Es la columna que completa en el semáforo.</small></label>
  </>;
}

const DosContrasenas = () => <>
  <label>Contraseña nueva<input name="nueva" type="password" minLength={8} maxLength={200} autoComplete="new-password" required /><small>Al menos 8 caracteres.</small></label>
  <label>Repetila<input name="repetida" type="password" maxLength={200} autoComplete="new-password" required /></label>
</>;

function repetida(f: FormData): string {
  if (f.get("nueva") !== f.get("repetida")) throw new Error("Las contraseñas no coinciden.");
  return String(f.get("nueva"));
}

export function CambiarContrasena({ onCerrar }: { onCerrar: () => void }) {
  return (
    <Formulario titulo="Cambiar mi contraseña" accion="Cambiar" onCerrar={onCerrar} onEnviar={(f) => pedir("/sesion/contrasena", "PUT", { actual: f.get("actual"), nueva: repetida(f) })}>
      <label>Contraseña actual<input name="actual" type="password" autoComplete="current-password" required autoFocus /></label>
      <DosContrasenas />
      <small>Si tenés el sistema abierto en otro navegador, ahí se cierra.</small>
    </Formulario>
  );
}
