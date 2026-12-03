/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// `npm run dev`       -> proxies /api to the FastAPI backend on :8765 (dashboard/api); QVR_API overrides the target
//                        (e.g. QVR_API=http://localhost:8766 for a second backend from a worktree).
// `npm run dev:mock`  -> mode "mock": msw intercepts /api in the browser (mock/handlers.ts).
export default defineConfig(({ mode }) => ({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    proxy:
      mode === "mock"
        ? undefined
        : { "/api": { target: process.env.QVR_API ?? "http://localhost:8765", changeOrigin: false } },
  },
  build: { sourcemap: true, chunkSizeWarningLimit: 900 },
  test: {
    environment: "jsdom",
    globals: false,
    setupFiles: ["./src/test/setup.ts"],
    include: ["src/**/*.test.{ts,tsx}", "mock/**/*.test.ts"],
    css: false,
  },
}));
