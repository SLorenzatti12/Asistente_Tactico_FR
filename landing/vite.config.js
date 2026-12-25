import { defineConfig } from "vite";

// Rutas relativas: se puede servir desde cualquier carpeta (por ejemplo, GitHub Pages).
export default defineConfig({ base: "./", build: { chunkSizeWarningLimit: 800, rollupOptions: { input: { main: "index.html" } } } });
