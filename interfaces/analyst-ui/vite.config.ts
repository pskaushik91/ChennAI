import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

import { UI_PORT } from "./src/endpoints.generated";

export default defineConfig({
  plugins: [react()],
  server: {
    port: UI_PORT, // config/services.toml, via `make gen` (P66)
    strictPort: true,
  },
});
