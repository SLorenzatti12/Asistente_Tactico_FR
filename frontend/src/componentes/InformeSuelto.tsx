import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import { soloIncluido } from "../lib/informe";
import { Marca } from "./basicos";
import { HojaInforme, type DatosHoja } from "./HojaInforme";

export const ID_DATOS = "datos-del-informe";

/** El informe en una página aparte, sin el sistema detrás. */
export const InformeSuelto = (datos: DatosHoja) => (
  <HojaInforme {...datos}>
    <p className="marca"><Marca /></p>
    <button type="button" className="principal no-imprimir" onClick={() => print()}>Imprimir o guardar en PDF</button>
  </HojaInforme>
);

const texto = (url: string) => fetch(url).then((r) => { if (!r.ok) throw new Error(url); return r.text(); });
const enBase64 = (url: string) => fetch(url).then((r) => r.blob()).then((b) => new Promise<string>((listo, falla) => {
  const f = new FileReader();
  f.onload = () => listo(f.result as string);
  f.onerror = () => falla(f.error);
  f.readAsDataURL(b);
}));

/** Baja un solo archivo con todo adentro: estilos, fuentes, datos y este mismo programa, que al encontrar los
    datos muestra el informe en vez del sistema (main.tsx). No manda nada a ningún lado.
    shortcut: usa los archivos compilados, así que con `npm run dev` no anda. */
export async function bajarInforme(datos: DatosHoja): Promise<void> {
  const limpio: DatosHoja = { ...datos, tiempos: soloIncluido(datos.tiempos, datos.borrador.fuera) };
  const [programa, estilos] = await Promise.all([
    texto(document.querySelector<HTMLScriptElement>("script[type=module][src]")!.src),
    texto(document.querySelector<HTMLLinkElement>("link[rel=stylesheet]")!.href),
  ]);
  const fuentes = new Map(await Promise.all([...new Set(estilos.match(/\/assets\/[^)]+\.woff2/g))].map(async (u) => [u, await enBase64(u)] as const)));
  const css = estilos.replace(/,url\([^)]+\.woff\)\s*format\("woff"\)/g, "").replace(/\/assets\/[^)]+\.woff2/g, (u) => fuentes.get(u)!);

  // Ya dibujado: donde no corre JavaScript (la vista previa de un iPhone) se lee igual, sin las animaciones.
  const raiz = document.createElement("div"), aparte = createRoot(raiz);
  flushSync(() => aparte.render(<InformeSuelto {...limpio} />));
  const dibujado = raiz.innerHTML, titulo = `Informe: ${datos.nombre}`.replaceAll("&", "&amp;").replaceAll("<", "&lt;");
  aparte.unmount();
  // "<" escapado en los <script>: ni un comentario ni el programa pueden cerrarlos antes de tiempo.
  const pagina = `<!doctype html>
<html lang="es-AR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>${titulo}</title>
<style>${css}</style></head>
<body><div id="raiz">${dibujado}</div>
<script type="application/json" id="${ID_DATOS}">${JSON.stringify(limpio).replaceAll("<", "\\u003c")}</script>
<script type="module">${programa.replace(/<(\/script|script|!--)/gi, "\\x3C$1")}</script></body></html>`;

  const enlace = document.createElement("a");
  enlace.href = URL.createObjectURL(new Blob([pagina], { type: "text/html" }));
  enlace.download = `Informe ${datos.nombre.replace(/[\\/:*?"<>|]/g, "-")}.html`;
  enlace.click();
  setTimeout(() => URL.revokeObjectURL(enlace.href), 60_000);
}
