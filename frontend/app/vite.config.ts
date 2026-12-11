import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import basicSsl from "@vitejs/plugin-basic-ssl";

// The page talks to /ws/session on its own origin; Vite proxies it to the agent.
//   npm run dev        -> Karan's backend on ws://localhost:8080
//   npm run dev:fake   -> the fake server (npm run fake-server) on ws://localhost:8090
// Phone testing: the mic and Wake Lock need a secure page. Either use USB port forwarding
// (adb reverse tcp:5173 tcp:5173, then open http://localhost:5173/j/4821 on the phone),
// or run with HTTPS=1 for a self-signed https:// dev server on the Wi-Fi address.
// Deployed build: set VITE_WS_URL=wss://<backend>/ws/session.
export default defineConfig({
  plugins: [react(), ...(process.env.HTTPS ? [basicSsl()] : [])],
  server: {
    port: 5173,
    proxy: {
      "/ws": { target: process.env.WS_TARGET ?? "ws://localhost:8080", ws: true, changeOrigin: true },
    },
  },
  test: { environment: "node" },
} as any);
