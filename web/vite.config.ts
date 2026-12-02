import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The FastAPI app serves web/dist in production; in dev, Vite proxies the API to it.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "dist", emptyOutDir: true, chunkSizeWarningLimit: 1500 },
  server: { proxy: { "/api": "http://localhost:8000", "/health": "http://localhost:8000" } },
});
