import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const proxy = { "/api/v1": env.FYAG_BACKEND_URL || "http://127.0.0.1:8000" };

  return {
    server: { proxy },
    preview: { proxy },
    plugins: [
      react(),
      VitePWA({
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
