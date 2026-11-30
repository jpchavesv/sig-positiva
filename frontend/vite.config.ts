import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  server: {
    allowedHosts: ["localhost", "host.docker.internal", "sig-positiva-e2e-web"],
    watch: {
      ignored: ["**/playwright-report/**", "**/test-results/**"],
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    globals: true,
    exclude: ["e2e/**", "node_modules/**"],
    css: true,
  },
});
