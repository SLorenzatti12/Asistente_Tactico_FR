import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: { assetsInlineLimit: 0 },   // la política de contenido de la API no admite data: en las fuentes
  server: { host: "127.0.0.1", proxy: { "/api": "http://127.0.0.1:8000" } },
});
