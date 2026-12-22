import { useEffect, useMemo, useRef, useState } from "react";
import { Reloj } from "../lib/reloj";

/** El reloj de un <video> (o uno propio, si el partido no tiene video). Se pausa al salir de la vista. */
export function useReloj(video: HTMLVideoElement | null, duracion: number): Reloj {
  const reloj = useMemo(() => new Reloj(video, duracion), [video, duracion]);
  useEffect(() => () => { if (reloj.andando) reloj.alternar(); }, [reloj]);
  return reloj;
}

/** Llama a `dibujar(t)` antes de cada cuadro de pantalla en que el tiempo cambió. */
export function useCuadros(reloj: Reloj, dibujar: (t: number) => void): void {
  const fn = useRef(dibujar);
  useEffect(() => { fn.current = dibujar; fn.current(reloj.t); });
  useEffect(() => {
    let id = 0, antes = NaN;
    const paso = () => {
      const t = reloj.t;
      if (t !== antes) { antes = t; fn.current(t); }
      id = requestAnimationFrame(paso);
    };
    paso();
    return () => cancelAnimationFrame(id);
  }, [reloj]);
}

/** El tiempo como estado de React, cinco veces por segundo: para los números, que no hace falta redibujar más seguido. */
export function useTiempo(reloj: Reloj): { t: number; andando: boolean } {
  const [t, setT] = useState(reloj.t), [andando, setAndando] = useState(reloj.andando);
  useEffect(() => {
    const leer = () => { setT(reloj.t); setAndando(reloj.andando); };
    leer();
    const id = setInterval(leer, 200);
    return () => clearInterval(id);
  }, [reloj]);
  return { t, andando };
}
