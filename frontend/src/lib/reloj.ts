// El tiempo del partido. Lo lleva el <video>; si no hay video, un reloj propio.
export class Reloj {
  readonly video: HTMLVideoElement | null;
  readonly duracion: number;
  private t0 = 0;
  private desde: number | null = null;   // performance.now() al arrancar, sin video
  constructor(video: HTMLVideoElement | null, duracion: number) {
    this.video = video;
    this.duracion = duracion;
  }
  get t(): number {
    if (this.video) return this.video.currentTime;
    const t = this.desde === null ? this.t0 : this.t0 + (performance.now() - this.desde) / 1000;
    return Math.min(t, this.duracion);
  }
  get andando(): boolean {
    return this.video ? !this.video.paused : this.desde !== null && this.t < this.duracion;
  }
  ir(t: number): void {
    const destino = Math.max(0, Math.min(this.duracion, t)), video = this.video;
    if (!video) {
      this.t0 = destino;
      if (this.desde !== null) this.desde = performance.now();
    } else if (video.readyState >= 1) video.currentTime = destino;
    else video.addEventListener("loadedmetadata", () => { video.currentTime = destino; }, { once: true });
  }
  alternar(): void {
    if (this.video) { if (this.video.paused) void this.video.play().catch(() => {}); else this.video.pause(); }
    else if (this.andando) { this.t0 = this.t; this.desde = null; }
    else { if (this.t0 >= this.duracion) this.t0 = 0; this.desde = performance.now(); }
  }
}
