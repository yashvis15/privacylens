import { defineConfig, devices } from "@playwright/test";

// Starts the backend (rules baseline + hash embeddings, so no model or downloads) and the Vite dev server.
const backendCmd = process.env.BACKEND_CMD ??
  "cd ../backend && LLM_BACKEND=rules EMBED_BACKEND=hash DB_PATH=/tmp/privacylens-e2e.db CHROMA_PATH=/tmp/privacylens-e2e-chroma RATE_LIMIT_PER_MINUTE=0 python -m uvicorn app.main:app --port 8000";

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  use: { baseURL: "http://localhost:5173", trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], channel: process.env.PW_CHANNEL || undefined } },
    { name: "mobile", use: { ...devices["Pixel 7"], channel: process.env.PW_CHANNEL || undefined } },
  ],
  webServer: [
    { command: backendCmd, url: "http://localhost:8000/health", reuseExistingServer: !process.env.CI, timeout: 120_000 },
    { command: "npm run dev", url: "http://localhost:5173", reuseExistingServer: !process.env.CI, timeout: 60_000 },
  ],
});
