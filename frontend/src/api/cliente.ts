// Única puerta a la API: ninguna pantalla llama a fetch por su cuenta.
import { useCallback, useEffect, useRef, useState } from "react";
import type { components } from "./esquema";

type E = components["schemas"];
export type Usuario = E["Usuario"];
export type Partido = E["Partido"];
export type Posiciones = E["Posiciones"];
export type Evento = E["Evento"];
export type Parada = E["Parada"];
export type TipoEvento = E["TipoEvento"];
export type Jugador = E["Jugador"];
export type Momento = E["Momento"];
export type Momentos = E["Momentos"];
export type Criterios = Required<E["Criterios"]>;
export type Opiniones = E["Opiniones"];
export type InformeTiempo = E["InformeTiempo"];
export type Semaforo = E["Semaforo"];
export type FilaSemaforo = E["FilaSemaforo"];
export type EquipoClub = E["EquipoClub"];
export type JugadorPlantel = E["JugadorPlantel"];
export type Importados = E["Importados"];
export type Cuenta = E["Cuenta"];
export type Registro = E["Registro"];
export type Estadio = E["Estadio"];
export type Carga = E["Carga"];
export type Cargas = E["Cargas"];
export type Encuadre = E["EncuadreSugerido"];
export type Cancha = E["Cancha"];
export type PuntoMarcado = E["Punto"];
export type Prueba = E["Prueba"];
export type PruebaTramo = E["PruebaTramo"];
export type Equipo = "home" | "away";

export class ErrorApi extends Error {
  estado: number;
  constructor(estado: number, mensaje: string) {
    super(mensaje);
    this.estado = estado;
  }
}

/** App.tsx lo usa para volver a la pantalla de ingreso. */
export const sesionVencida = new EventTarget();

export async function pedir<T>(ruta: string, metodo = "GET", cuerpo?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api${ruta}`, {
      method: metodo,
      headers: cuerpo === undefined ? undefined : { "Content-Type": "application/json" },
      body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    });
  } catch {
    throw new ErrorApi(0, "No hay conexión con el sistema. Fijate que siga abierto, o revisá tu conexión.");
  }
  if (r.status === 204) return undefined as T;
  const datos = await r.json().catch(() => null);
  if (r.ok) return datos as T;
  if (r.status === 401 && ruta !== "/sesion") sesionVencida.dispatchEvent(new Event("vencida"));
  throw new ErrorApi(r.status, typeof datos?.detail === "string" ? datos.detail : "Algo falló. Probá de nuevo.");
}

/** El archivo va tal cual, sin pasar por la memoria. Con XMLHttpRequest porque fetch no dice cuánto lleva subido. */
export function subirVideo(datos: { partido: string; tiempo: string; estadio: string }, archivo: File, avance: (porcentaje: number) => void): Promise<Carga> {
  return new Promise((listo, fallo) => {
    const r = new XMLHttpRequest();
    r.open("PUT", `/api/cargas?${new URLSearchParams({ ...datos, archivo: archivo.name })}`);
    r.responseType = "json";
    r.upload.onprogress = (e) => { if (e.lengthComputable) avance(Math.round((e.loaded / e.total) * 100)); };
    r.onload = () => {
      if (r.status === 201) return listo(r.response as Carga);
      if (r.status === 401) sesionVencida.dispatchEvent(new Event("vencida"));
      fallo(new ErrorApi(r.status, typeof r.response?.detail === "string" ? r.response.detail : "No se pudo subir el video. Probá de nuevo."));
    };
    r.onerror = () => fallo(new ErrorApi(0, "Se cortó la subida. Fijate que el sistema siga abierto y que haya lugar en el disco."));
    r.send(archivo);
  });
}

export const rutaPartido = (nombre: string) => `/partidos/${encodeURIComponent(nombre)}`;
export const mensajeDe = (e: unknown) => (e instanceof Error ? e.message : "Algo falló. Probá de nuevo.");

export interface Datos<T> {
  datos: T | null;
  error: string | null;
  cargando: boolean;
  recargar: () => Promise<void>;
}

/** Lee una ruta y la vuelve a leer cuando cambia o cuando la vista vuelve a mostrarse. `null`: todavía no hay qué leer. */
export function useDatos<T>(ruta: string | null): Datos<T> {
  const [estado, setEstado] = useState<{ ruta: string | null; datos: T | null; error: string | null }>({ ruta, datos: null, error: null });
  const vigente = useRef(0);
  const recargar = useCallback(async () => {
    const pedido = ++vigente.current;
    if (ruta === null) return;
    try {
      const datos = await pedir<T>(ruta);
      if (pedido === vigente.current) setEstado({ ruta, datos, error: null });
    } catch (e) {
      if (pedido === vigente.current) setEstado((antes) => ({ ruta, datos: antes.ruta === ruta ? antes.datos : null, error: mensajeDe(e) }));
    }
  }, [ruta]);
  useEffect(() => {
    void recargar();
    return () => { vigente.current++; };
  }, [recargar]);
  const mio = estado.ruta === ruta;
  const datos = mio ? estado.datos : null;
  const error = mio ? estado.error : null;
  return { datos, error, cargando: ruta !== null && datos === null && error === null, recargar };
}
