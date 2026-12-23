// El movimiento de la interfaz. Cómo se ve está en estilos.css ("Movimiento"); acá, cuándo empieza.
import { flushSync } from "react-dom";

const quieto = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

let ultima: ViewTransition | null = null;

/** Cambia la pantalla fundiendo la de antes con la nueva. Mientras dura, `tipo` queda en <html data-cambio>
    y `sentido` (-1, 0 o 1) en --sentido, para la hoja de estilos. Sin soporte del navegador, cambia igual. */
export function conTransicion(tipo: "vista" | "entrar" | "visor", cambiar: () => void, sentido = 0): void {
  if (!("startViewTransition" in document) || quieto()) return cambiar();
  const raiz = document.documentElement;
  raiz.dataset.cambio = tipo;
  raiz.style.setProperty("--sentido", String(Math.sign(sentido)));
  const esta = ultima = document.startViewTransition(() => flushSync(cambiar));
  esta.ready.catch(() => {});   // no se llegó a animar (otra empezó antes, o la pestaña no se ve): el cambio se hizo igual
  void esta.finished.finally(() => { if (ultima === esta) delete raiz.dataset.cambio; });
}

const dibujados = new WeakSet<Element>();   // al volver a una vista no se dibujan de nuevo

/** Para el `ref` de un gráfico: lo marca con `data-entra` hasta que termina de dibujarse, "espera" y, la primera vez
    que se ve, "ya". Sin la marca el gráfico está entero: así sale en papel y donde no corre JavaScript. */
export function entrada(el: HTMLElement | null) {
  if (!el?.isConnected || dibujados.has(el)) return;   // suelto: la página para compartir se arma fuera del documento
  el.dataset.entra = "espera";
  const o = new IntersectionObserver(([e]) => {
    if (!e!.isIntersecting) return;
    o.disconnect();
    dibujados.add(el);
    el.dataset.entra = "ya";
    setTimeout(() => { delete el.dataset.entra; }, 2500);   // más que la animación más larga
  }, { threshold: 0.2 });
  o.observe(el);
  return () => o.disconnect();
}

/** Llama a `paso(k)` en cada cuadro, con k de 0 a 1 frenando al final. Devuelve cómo cortarla. */
export function animar(ms: number, paso: (k: number) => void): () => void {
  if (quieto()) { paso(1); return () => {}; }
  const comienzo = performance.now();
  let id = 0;
  const cuadro = (ahora: number) => {
    const falta = 1 - Math.min(1, Math.max(0, ahora - comienzo) / ms);
    paso(1 - falta ** 3);
    if (falta) id = requestAnimationFrame(cuadro);
  };
  cuadro(comienzo);
  return () => cancelAnimationFrame(id);
}
