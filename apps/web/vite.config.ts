import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  base: "./",
  plugins: [
    react(),
    VitePWA({
      registerType: "autoUpdate",
      workbox: {
        skipWaiting: true,
        clientsClaim: true,
        cleanupOutdatedCaches: true,
        maximumFileSizeToCacheInBytes: 16 * 1024 * 1024,
        globPatterns: ["**/*.{js,css,html,wasm,svg,png,webp,pdf,json}"],
        runtimeCaching: [
          {
            urlPattern: /^https:\/\/cdn\.warframestat\.us\/img\/.*/i,
            handler: "CacheFirst",
            options: {
              cacheName: "wf-cdn-images",
              expiration: {
                maxEntries: 1500,
                maxAgeSeconds: 60 * 60 * 24 * 30,
              },
              cacheableResponse: {
                statuses: [0, 200],
              },
            },
          },
        ],
      },
      manifest: {
        name: "Cephalon Apex — Warframe Ultimate Helper",
        short_name: "Cephalon Apex",
        description: "Offline-first Warframe MR16-22 to LR4-6 mastery, modding, damage sim, and Knowledge Pack workbench",
        theme_color: "#0f1115",
        background_color: "#0f1115",
        display: "standalone",
      },
    }),
  ],
  build: {
    target: "esnext",
  },
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
      "/media": {
        target: "http://127.0.0.1:8765",
        changeOrigin: true,
      },
    },
  },
});
