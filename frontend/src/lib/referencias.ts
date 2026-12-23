// Cómo se le dice a cada punto y línea de la cancha (los nombres del sistema están en backend/src/homography/calibrate.py).
// "Lejano" es el lado de arriba de la imagen; "cercano", el de abajo.
const SUELTOS: Record<string, string> = {
  centro_cancha: "Centro de la cancha",
  mitad_linea_sup: "Línea media, en la banda lejana", mitad_linea_inf: "Línea media, en la banda cercana",
  circulo_mitad_sup: "Círculo central con la línea media, lado lejano", circulo_mitad_inf: "Círculo central con la línea media, lado cercano",
  area_grande_borde_der: "Medio del frente del área grande, derecha",
};
const PARTES: Record<string, string> = {
  esquina: "Córner", penal: "Punto penal", poste: "Pie del poste", arco_area: "Medialuna con el área grande",
  area_chica: "Área chica, en la línea de fondo", area_chica_frente: "Área chica, esquina de adelante", area_grande: "Área grande",
};
export function nombrePunto(id: string): string {
  if (SUELTOS[id]) return SUELTOS[id];
  const [, parte = id, lejos, lado] = /^(.+?)(?:_(sup|inf))?_(izq|der)$/.exec(id) ?? [];
  // En el área grande, el punto de la izquierda está sobre la línea de fondo y el de la derecha, en el frente.
  const donde = parte === "area_grande" ? (lado === "izq" ? ", en la línea de fondo" : ", esquina de adelante") : "";
  return `${PARTES[parte] ?? id}${donde}, ${lado === "izq" ? "izquierda" : "derecha"}${lejos ? (lejos === "sup" ? ", lado lejano" : ", lado cercano") : ""}`;
}

const LINEAS: Record<string, string> = {
  banda_lejana: "la banda lejana", banda_cercana: "la banda cercana", fondo_izq: "la línea de fondo izquierda", fondo_der: "la línea de fondo derecha",
  linea_media: "la línea media", circulo_central: "el círculo central", area_grande_izq: "el área grande izquierda", area_grande_der: "el área grande derecha",
  area_chica_izq: "el área chica izquierda", area_chica_der: "el área chica derecha",
};
export const nombreLinea = (id: string) => LINEAS[id] ?? id;

export const enumerar = (cosas: string[]) => (cosas.length < 2 ? cosas.join("") : `${cosas.slice(0, -1).join(", ")} y ${cosas.at(-1)}`);

/** "unos 12 minutos", "menos de un minuto" */
export const cuantoFalta = (segundos: number) => (segundos < 60 ? "menos de un minuto" : segundos < 90 ? "un minuto" : `unos ${Math.round(segundos / 60)} minutos`);
