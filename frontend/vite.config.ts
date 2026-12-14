import { readFileSync } from "node:fs";
import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

const approvedHtml = new URL("./src/design/FYAG-Fase-I.html", import.meta.url);

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const demo = env.VITE_DEMO_MODE === "true";
  const proxy = { "/api/v1": env.FYAG_BACKEND_URL || "http://127.0.0.1:8000" };

  return {
    server: { proxy },
    preview: { proxy },
    plugins: [
      react(),
      demo && {
        name: "fyag-approved-demo",
        configureServer(server) {
          server.middlewares.use((request, response, next) => {
            const path = request.url?.split("?")[0];
            if (request.method !== "GET" || (path !== "/" && path !== "/index.html" && path !== "/src/design/FYAG-Fase-I.html")) return next();
            response.setHeader("Content-Type", "text/html; charset=utf-8");
            response.setHeader("Cache-Control", "no-store");
            response.end(readFileSync(approvedHtml));
          });
        },
        generateBundle: {
          order: "post",
          handler(_options, bundle) {
            const entry = bundle["index.html"];
            if (!entry || entry.type !== "asset") this.error("Falta el documento de inicio de la demo FYAG.");
            entry.source = readFileSync(approvedHtml);
          }
        }
      },
      !demo && VitePWA({
        registerType: "autoUpdate",
        manifest: {
          name: "FYAG | Gestión",
          short_name: "FYAG",
          description: "Gestión de inventario, obras y operaciones de Frío y Agroindustria.",
          theme_color: "#172b4d",
          background_color: "#f6f8fb",
          display: "standalone",
          start_url: "/",
          icons: [
            {
              src: "/icons/app-icon.svg",
              sizes: "any",
              type: "image/svg+xml",
              purpose: "any maskable"
            }
          ]
        },
        workbox: {
          inlineWorkboxRuntime: true,
          navigateFallback: "/index.html",
          navigateFallbackDenylist: [/^\/api\//],
          globPatterns: ["**/*.{js,css,html,svg,png,ico,webmanifest}"]
        }
      })
    ]
  };
});
