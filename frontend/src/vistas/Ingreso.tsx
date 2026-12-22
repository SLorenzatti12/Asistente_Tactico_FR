import { useState } from "react";
import { mensajeDe, pedir, type Usuario } from "../api/cliente";
import { Aviso } from "../componentes/basicos";

export function Ingreso({ motivo, onIngreso }: { motivo: string | null; onIngreso: (u: Usuario) => void }) {
  const [error, setError] = useState<string | null>(null), [ocupado, setOcupado] = useState(false);
  const ingresar = async (f: FormData) => {
    setOcupado(true);
    setError(null);
    try {
      onIngreso(await pedir<Usuario>("/sesion", "POST", { usuario: f.get("usuario"), contrasena: f.get("contrasena") }));
    } catch (e) { setError(mensajeDe(e)); setOcupado(false); }
  };
  return (
    <main className="ingreso">
      <form onSubmit={(e) => { e.preventDefault(); void ingresar(new FormData(e.currentTarget)); }}>
        <h1><img src="/icono.svg" alt="" />Veta Analytics</h1>
        {motivo && !error && <p role="status">{motivo}</p>}
        <label>Usuario<input name="usuario" autoComplete="username" autoCapitalize="none" autoFocus required /></label>
        <label>Contraseña<input name="contrasena" type="password" autoComplete="current-password" required /></label>
        {error && <Aviso texto={error} />}
        <button className="principal" disabled={ocupado}>{ocupado ? "Ingresando…" : "Ingresar"}</button>
        <small>Si olvidaste la contraseña, la cambia quien administra el sistema en el club.</small>
      </form>
    </main>
  );
}
