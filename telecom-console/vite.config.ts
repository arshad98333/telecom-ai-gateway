import path from "node:path";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig(({ command, mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  if (command === "build" && (env.VITE_DEV_TOKEN || process.env.VITE_DEV_TOKEN)) {
    throw new Error("VITE_DEV_TOKEN must not be embedded in a production bundle.");
  }
  return {
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:9000",
        changeOrigin: true,
      },
      "/middleware": {
        target: "http://127.0.0.1:9000",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/middleware/, ""),
      },
      "/mcp": {
        target: "http://127.0.0.1:8080",
        changeOrigin: true,
      },
      "/ops": {
        target: "http://127.0.0.1:8080",
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/ops/, ""),
      },
    },
  },
  };
});
