import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, forward API and upload requests to FastAPI on port 8000.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://127.0.0.1:8000", "/uploads": "http://127.0.0.1:8000" } },
});
