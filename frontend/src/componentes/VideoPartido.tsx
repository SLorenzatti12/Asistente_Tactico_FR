// El video y, encima, las marcas de los jugadores: un aro en los pies y el número, si no pisa a otro.
// El archivo viene sin marcas; por eso se pueden sacar. Si trae las cajas grabadas (partidos viejos), no se dibuja nada.
import { useEffect, useMemo, useRef, useState, type Ref } from "react";
import type { Posiciones } from "../api/cliente";
import { marcasEn, numerosQueEntran, type Etiqueta } from "../lib/posiciones";
import type { Reloj } from "../lib/reloj";
import { coloresDe } from "./Cancha";
import { useCuadros } from "./useReloj";

const LETRA = 12, NADIE: number[] = [];

export function VideoPartido({ base, posiciones, reloj, destacados = NADIE, video, onProporcion, onError }: {
  base: string; posiciones: Posiciones; reloj: Reloj; destacados?: number[]; video: Ref<HTMLVideoElement>;
  onProporcion?: (p: number) => void; onError?: () => void;
}) {
  const lienzo = useRef<HTMLCanvasElement>(null), escritos = useRef(new Set<number>());
  const [ver, setVer] = useState(true), [, setTamano] = useState("");
  const elegidos = useMemo(() => new Set(destacados), [destacados]);
  const conMarcas = posiciones.en_video !== null;

  useEffect(() => {
    if (!lienzo.current) return;
    const o = new ResizeObserver(([e]) => setTamano(`${e!.contentRect.width} ${e!.contentRect.height}`));
    o.observe(lienzo.current);
    return () => o.disconnect();
  }, []);

  useCuadros(reloj, (t) => {
    const el = lienzo.current, v = reloj.video, g = el?.getContext("2d");
    if (!el || !g || !v?.videoWidth || !el.clientWidth) return;
    const dpr = window.devicePixelRatio || 1, w = el.clientWidth, h = el.clientHeight;
    if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) { el.width = Math.round(w * dpr); el.height = Math.round(h * dpr); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, w, h);
    if (!ver) return;
    // El video entra completo en su caja (object-fit: contain), con franjas si la proporción no es la misma.
    const k = Math.min(w / v.videoWidth, h / v.videoHeight), dx = (w - v.videoWidth * k) / 2, dy = (h - v.videoHeight * k) / 2;
    const c = coloresDe(el);
    const gente = marcasEn(posiciones, t).flatMap((m) => (m.enVideo && (m.clase === "player" || m.clase === "goalkeeper")
      ? [{ track: m.track, equipo: m.equipo, x: dx + m.enVideo.x * k, y: dy + m.enVideo.pies * k, alto: m.enVideo.alto * k }] : []));

    for (const { x, y: pies, alto, equipo } of gente) {
      const r = Math.max(6, alto * 0.3), ry = r * 0.42, y = pies - ry * 0.7;
      g.beginPath();
      if (equipo === "away") g.roundRect(x - r, y - ry, 2 * r, 2 * ry, 1); else g.ellipse(x, y, r, ry, 0, 0, 2 * Math.PI);
      g.lineWidth = 3; g.strokeStyle = c.fondo; g.globalAlpha = 0.45; g.stroke();
      g.lineWidth = 1.5; g.strokeStyle = c[equipo ?? "otro"]; g.globalAlpha = 1; g.stroke();
    }

    g.textAlign = "center"; g.textBaseline = "middle";
    g.font = `600 ${LETRA}px "Chakra Petch", sans-serif`;
    const etiquetas: Etiqueta[] = gente.filter((m) => !elegidos.has(m.track))
      .map((m) => ({ track: m.track, x: m.x, y: m.y + LETRA * 0.75, ancho: g.measureText(String(m.track)).width + 4, alto: LETRA }));
    const cuerpos = gente.map((m) => ({ track: m.track, x: m.x, y: m.y - m.alto / 2, ancho: m.alto * 0.3, alto: m.alto }));
    escritos.current = numerosQueEntran(etiquetas, cuerpos, escritos.current);
    g.lineWidth = 3; g.lineJoin = "round"; g.strokeStyle = c.fondo; g.fillStyle = c.tiza;
    for (const e of etiquetas) {
      if (!escritos.current.has(e.track)) continue;
      g.strokeText(String(e.track), e.x, e.y);
      g.fillText(String(e.track), e.x, e.y);
    }
    // Al que se vino a ver se lo señala desde arriba, siempre.
    for (const m of gente) {
      if (!elegidos.has(m.track)) continue;
      const texto = String(m.track), ancho = g.measureText(texto).width + 14, y = m.y - m.alto - 8;
      g.fillStyle = c.acento;
      g.beginPath(); g.roundRect(m.x - ancho / 2, y - 20, ancho, 20, 5); g.fill();
      g.beginPath(); g.moveTo(m.x - 5, y - 0.5); g.lineTo(m.x + 5, y - 0.5); g.lineTo(m.x, y + 5); g.fill();
      g.fillStyle = c.fondo;
      g.fillText(texto, m.x, y - 9);
    }
  });

  return (
    <div className="video">
      <video ref={video} src={`/api${base}/video`} playsInline preload="auto" aria-label="Video del partido" onClick={() => reloj.alternar()}
             onLoadedMetadata={(e) => { onProporcion?.(e.currentTarget.videoWidth / e.currentTarget.videoHeight); setTamano("listo"); }} onError={onError} />
      {conMarcas && <canvas ref={lienzo} aria-hidden="true" />}
      {conMarcas && <button type="button" aria-pressed={ver} onClick={() => setVer(!ver)}>Marcas</button>}
    </div>
  );
}
