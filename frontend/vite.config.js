import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Les appels /api/... sont relayés vers l'API FastAPI (pas de réglage CORS nécessaire).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
  test: { environment: "jsdom", globals: true, setupFiles: "./src/setupTests.js" },
});
