import { useEffect, useRef, type ReactNode } from "react";

export function Aviso({ texto, reintentar }: { texto: string; reintentar?: () => void }) {
  return (
    <div className="aviso" role="alert">
      <p>{texto}</p>
      {reintentar && <button type="button" onClick={reintentar}>Reintentar</button>}
    </div>
  );
}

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
    <dialog ref={ref} aria-label={titulo} onCancel={(e) => { e.preventDefault(); onCerrar(); }}
            onClick={(e) => { if (e.target === ref.current) onCerrar(); }}>
      <div className="dialogo">
        <h2>{titulo}</h2>
        {children}
      </div>
    </dialog>
  );
}

/** El equipo, con su color y su forma (la misma que en la cancha). */
export function Escudo({ equipo }: { equipo: "home" | "away" | null }) {
  return <span className={`escudo ${equipo ?? "ambos"}`} aria-hidden="true" />;
}
