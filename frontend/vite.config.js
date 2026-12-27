import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { lanUrls } from "./scripts/lan-urls.mjs";

const PORT = 5173;
// The browser only ever talks to this server. API calls under /api are passed on to the
// FastAPI backend on the laptop, so phones need one address and no CORS setup.
const proxy = {
  "/api": {
    target: process.env.API_TARGET || "http://127.0.0.1:8000",
    changeOrigin: true,
    rewrite: (path) => path.replace(/^\/api/, ""),
    configure: (p) => {
      p.on("proxyReq", (req) => req.removeHeader("origin"));
      // Live updates stay open. If the backend stops, drop the phone's side too, so it
      // sees the break at once and starts reconnecting.
      p.on("proxyRes", (from, _req, to) => from.on("close", () => from.complete || to.destroy()));
    },
  },
};

export default defineConfig({
  plugins: [react()],
  define: { __LAN_URLS__: JSON.stringify(lanUrls(PORT)) },
  server: { host: true, port: PORT, strictPort: true, proxy },
  preview: { host: true, port: PORT, strictPort: true, proxy },
});
