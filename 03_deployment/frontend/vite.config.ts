import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const backendUrl = env.VITE_BACKEND_URL || "http://localhost:8000";
  const edgePreviewUrl = env.VITE_EDGE_PREVIEW_URL || "http://localhost:8001";

  return {
    plugins: [react()],
    server: {
      port: 8501,
      host: true,
      proxy: {
        "/api": { target: backendUrl, changeOrigin: true },
        "/health": { target: backendUrl, changeOrigin: true },
        "/metrics": { target: backendUrl, changeOrigin: true },
        "/ws": { target: backendUrl, ws: true, changeOrigin: true },
        "/stream": { target: edgePreviewUrl, changeOrigin: true },
      },
    },
    preview: {
      port: 8501,
      host: true,
    },
  };
});
