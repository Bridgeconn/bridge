import { defineConfig } from "vite";
import { svelte } from "@sveltejs/vite-plugin-svelte";

export default defineConfig({
  plugins: [svelte()],
  clearScreen: false,
  // #287: two pages, the main window's and the splash window's.
  build: {
    rollupOptions: {
      input: { main: "index.html", splash: "splash.html", review: "review.html", alignment: "alignment.html", panel: "panel.html", printPreview: "print-preview.html" },
    },
  },
  server: {
    port: 1420,
    strictPort: true,
    watch: {
      ignored: ["**/src-tauri/target/**"],
    },
  },
});
