import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

const api = process.env.SUMMARIQ_API_URL ?? "http://127.0.0.1:8010";

/** The notices of copied components, because the build removes comments. */
const licenses: Plugin = {
  name: "licenses",
  generateBundle() {
    const files = ["THIRD_PARTY.md", "src/components/react-bits/LICENSE.md"];
    const source = files.map((file) => readFileSync(new URL(file, import.meta.url), "utf8")).join("\n\n");
    this.emitFile({ type: "asset", fileName: "licenses.txt", source });
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss(), licenses],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5180,
    strictPort: true,
    proxy: {
      "/api": { target: api, rewrite: (path) => path.replace(/^\/api/, "") },
    },
  },
});
