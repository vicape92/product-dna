import { defineConfig } from "@playwright/test";
const integrated = process.env.PRODUCTDNA_INTEGRATION === "1";
const baseURL = integrated ? "http://127.0.0.1:4129" : "http://127.0.0.1:4197";

export default defineConfig({
  testDir: "./tests",
  testMatch: integrated ? "**/*.integration.ts" : "**/*.spec.ts",
  use: {
    baseURL,
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  webServer: {
    command: integrated
      ? "../backend/.venv/bin/python ../backend/tests/serve_catalog.py"
      : "npm run preview -- --host 127.0.0.1 --port 4197 --strictPort",
    url: baseURL,
  },
});
