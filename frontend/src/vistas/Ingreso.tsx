import { useState } from "react";
import { mensajeDe, pedir, useDatos, type Usuario } from "../api/cliente";
import { Aviso, Marca } from "../componentes/basicos";

export function Ingreso({ motivo, onIngreso }: { motivo: string | null; onIngreso: (u: Usuario) => void }) {
  const [error, setError] = useState<string | null>(null), [ocupado, setOcupado] = useState(false);
  const demostracion = useDatos<boolean>("/sesion/invitado").datos;
  const ingresar = async (ruta: string, credenciales?: object) => {
    setOcupado(true);
    setError(null);
    try {
      onIngreso(await pedir<Usuario>(ruta, "POST", credenciales));
    } catch (e) { setError(mensajeDe(e)); setOcupado(false); }
  };
  return (
    <main className="ingreso">
      <svg className="ingreso-veta" aria-hidden="true"><path pathLength="1" d="M-200 0H0L11.5 11.5M11.25 10.9V4.5L15.75 0H230" /></svg>
      <form onSubmit={(e) => { e.preventDefault(); void ingresar("/sesion", Object.fromEntries(new FormData(e.currentTarget))); }}>
        <h1 className="marca"><Marca /></h1>
        <p className="lema">Todo lo que puede medirse, puede mejorarse.</p>
        {motivo && !error && <p role="status">{motivo}</p>}
        {demostracion && <>
          <button type="button" className="principal" disabled={ocupado} onClick={() => void ingresar("/sesion/invitado")}>Ver la demostración</button>
          <small>Un partido simulado, para recorrer el sistema sin usuario.</small>
        </>}
        <label>Usuario<input name="usuario" autoComplete="username" autoCapitalize="none" autoFocus required /></label>
        <label>Contraseña<input name="contrasena" type="password" autoComplete="current-password" required /></label>
        {error && <Aviso texto={error} />}
        <button className={demostracion ? undefined : "principal"} disabled={ocupado}>{ocupado ? "Ingresando…" : "Ingresar"}</button>
        <small>Si olvidaste la contraseña, la cambia quien administra el sistema en el club.</small>
      </form>
    </main>
  );
}
