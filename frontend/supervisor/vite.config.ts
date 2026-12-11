import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: /supervisor/* is proxied to the backend so the page needs no CORS.
//   SUPERVISOR_API=http://localhost:8081 npm run dev   (D's stand-alone dev server)
//   npm run dev                                         (Karan's backend on :8080)
// Production: set VITE_API_BASE to the backend URL at build time.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      "/supervisor": process.env.SUPERVISOR_API ?? "http://localhost:8080",
    },
  },
});
