import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ mode }) => {
  // No VITE_ API key: the development proxy keeps the service key on the server.
  const env = loadEnv(mode, process.cwd(), "");
  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        "/api": {
          target: env.API_PROXY_TARGET || "http://127.0.0.1:8000",
          headers: env.API_KEY ? { "X-API-Key": env.API_KEY } : {},
        },
        "/docs": env.API_PROXY_TARGET || "http://127.0.0.1:8000",
        "/openapi.json": env.API_PROXY_TARGET || "http://127.0.0.1:8000",
      },
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks: {
            charts: ["recharts"],
          },
        },
      },
    },
  };
});
