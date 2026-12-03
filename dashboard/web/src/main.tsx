import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { ThemeProvider } from "./theme/theme";
import { installKadoTokens } from "./theme/kado";
import { installBloombergTokens } from "./theme/bloomberg";
import "./index.css";

installKadoTokens();
installBloombergTokens();

async function boot() {
  if (import.meta.env.MODE === "mock") {
    // `npm run dev:mock`: msw service worker intercepts /api (mock/handlers.ts). Never bundled in `npm run build`.
    const { worker } = await import("../mock/browser");
    await worker.start({ onUnhandledRequest: "bypass", quiet: true });
  }
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <ThemeProvider>
        <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
          <App />
        </BrowserRouter>
      </ThemeProvider>
    </StrictMode>,
  );
}

void boot();

// `?measure=1`: viewport-fill report for the README (code-split; never loaded otherwise)
if (new URLSearchParams(window.location.search).has("measure")) void import("./lib/measure").then((m) => m.run());
