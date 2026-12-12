import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies the FastAPI backend so the app can always call relative /api paths.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    // Recharts + d3 dominate the bundle (~165 kB gzip); this app is a local
    // dashboard, so one chunk is fine and the default 500 kB warning is noise.
    chunkSizeWarningLimit: 700,
  },
});
