import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The browser talks to /api/*; Vite forwards it to the FastAPI backend (no CORS needed).
const backendPort = process.env.BACKEND_PORT || "8010";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: Number(process.env.FRONTEND_PORT || 5173),
    strictPort: true,
    proxy: {
      "/api": {
        target: `http://127.0.0.1:${backendPort}`,
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ""),
        timeout: 600000,
        proxyTimeout: 600000,
      },
    },
  },
});
