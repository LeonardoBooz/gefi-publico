import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { VitePWA } from "vite-plugin-pwa";

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // "prompt": versão nova espera a pessoa aceitar (ver ui/AvisoAtualizacao).
      // Trocar sozinho no meio de um formulário perderia o que foi digitado.
      registerType: "prompt",
      // O registro é feito pelo hook em AvisoAtualizacao, não por script injetado.
      injectRegister: null,
      includeAssets: ["favicon.ico", "marca/gefi-180.png"],
      manifest: {
        name: "Gefi — Gestor Financeiro",
        short_name: "Gefi",
        description: "Organize hoje. Construa o seu amanhã.",
        lang: "pt-BR",
        // Instalado, abre direto no app; sem sessão, a rota manda para o login.
        start_url: "/painel",
        scope: "/",
        display: "standalone",
        background_color: "#f4f6fa",
        theme_color: "#1b2e4b",
        icons: [
          { src: "/marca/gefi-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
          { src: "/marca/gefi-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
          { src: "/marca/gefi-maskable-192.png", sizes: "192x192", type: "image/png", purpose: "maskable" },
          { src: "/marca/gefi-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
        ],
      },
      workbox: {
        // Só a casca do app vai para o cache: HTML, JS, CSS e ícones.
        globPatterns: ["**/*.{js,css,html,ico,png,svg,woff2}"],
        // Rotas do SPA abertas sem rede caem no index.html do cache...
        navigateFallback: "/index.html",
        // ...menos a API, que NUNCA passa pelo cache: saldo velho num app
        // financeiro é pior que erro, e resposta com sessão não se guarda.
        navigateFallbackDenylist: [/^\/api\//],
        runtimeCaching: [],
        // Os tratadores de push e de clique na notificação (public/push-sw.js).
        importScripts: ["/push-sw.js"],
        cleanupOutdatedCaches: true,
      },
    }),
  ],
  server: {
    port: 5173,
    // O front chama /api/... e o Vite repassa para a API, então não há
    // CORS para configurar em desenvolvimento e o token não atravessa
    // origem diferente.
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (caminho) => caminho.replace(/^\/api/, ""),
      },
    },
  },
});
