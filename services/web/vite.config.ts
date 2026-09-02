import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    // Bind-mounted source on Windows/WSL does not emit inotify events reliably,
    // so fall back to polling for hot reload.
    watch: { usePolling: true },
    proxy: {
      "/api": { target: process.env.VITE_API_URL ?? "http://api:8000", changeOrigin: true },
    },
  },
});
