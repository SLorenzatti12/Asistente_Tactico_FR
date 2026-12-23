import { useEffect, useRef, useState, type ReactNode } from "react";
import { mensajeDe } from "../api/cliente";

export function Aviso({ texto, reintentar }: { texto: string; reintentar?: () => void }) {
  return (
    <div className="aviso" role="alert">
      <p>{texto}</p>
      {reintentar && <button type="button" onClick={reintentar}>Reintentar</button>}
    </div>
  );
}

/** El logo: la línea con su muesca y el nombre. */
export const Marca = () => (
  <><svg viewBox="-7.2 -1 29 13.3" aria-hidden="true"><path d="M-7.2 0H0L11.5 11.5M11.25 10.9V4.5L15.75 0H21.8" /></svg>veta</>
);

export const Cargando = ({ que }: { que: string }) => <p className="cargando" role="status">Cargando {que}…</p>;
export const Vacio = ({ children }: { children: ReactNode }) => <p className="vacio">{children}</p>;

export function Opciones<T extends string | number>({ nombre, opciones, valor, onCambio }: {
  nombre: string; opciones: readonly (readonly [T, string])[]; valor: T; onCambio: (v: T) => void;
}) {
  return (
    <div className="opciones" role="group" aria-label={nombre}>
      {opciones.map(([v, texto]) => (
        <button key={v} type="button" aria-pressed={v === valor} onClick={() => onCambio(v)}>{texto}</button>
      ))}
    </div>
  );
}

/** Ventana sobre la página. Esc y el fondo la cierran. */
export function Dialogo({ titulo, onCerrar, children }: { titulo: string; onCerrar: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog ref={ref} aria-label={titulo} onCancel={(e) => { e.preventDefault(); e.stopPropagation(); onCerrar(); }}
            onClick={(e) => { e.stopPropagation(); if (e.target === ref.current) onCerrar(); }}>
      <div className="dialogo">
        <h2>{titulo}</h2>
        {children}
      </div>
    </dialog>
  );
}

/** Ventana con campos: manda una vez por toque, muestra el error y se cierra cuando se guardó. */
export function Formulario({ titulo, accion, onEnviar, onCerrar, children }: {
  titulo: string; accion: string; onEnviar: (f: FormData) => Promise<unknown>; onCerrar: () => void; children: ReactNode;
}) {
  const [ocupado, setOcupado] = useState(false), [error, setError] = useState<string | null>(null);
  const enviar = async (f: FormData) => {
    setOcupado(true);
    setError(null);
    try { await onEnviar(f); onCerrar(); } catch (e) { setError(mensajeDe(e)); setOcupado(false); }
  };
  return (
    <Dialogo titulo={titulo} onCerrar={onCerrar}>
      <form onSubmit={(e) => { e.preventDefault(); e.stopPropagation(); if (!ocupado) void enviar(new FormData(e.currentTarget)); }}>
        {children}
        {error && <Aviso texto={error} />}
        <div className="pie"><button type="button" onClick={onCerrar}>Cancelar</button><button className="principal" disabled={ocupado}>{accion}</button></div>
      </form>
    </Dialogo>
  );
}

export const Confirmar = ({ children, onConfirmar, ...resto }: {
  titulo: string; accion: string; children: ReactNode; onConfirmar: () => Promise<unknown>; onCerrar: () => void;
}) => <Formulario {...resto} onEnviar={onConfirmar}><p>{children}</p></Formulario>;

/** El equipo, con su color y su forma (la misma que en la cancha). */
export function Escudo({ equipo }: { equipo: "home" | "away" | null }) {
  return <span className={`escudo ${equipo ?? "ambos"}`} aria-hidden="true" />;
}

export function Pestanas<T extends string>({ nombre, opciones, valor, onCambio }: { nombre: string; opciones: readonly (readonly [T, string])[]; valor: T; onCambio: (v: T) => void }) {
  return (
    <nav className="pestanas" aria-label={nombre}>
      {opciones.map(([v, texto]) => <button key={v} type="button" aria-current={v === valor ? "page" : undefined} onClick={() => onCambio(v)}>{texto}</button>)}
    </nav>
  );
}
