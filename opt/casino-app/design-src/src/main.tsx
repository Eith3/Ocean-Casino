import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { CasinoApp } from "@/app";
import "@/styles.css";

const w = window as unknown as { Telegram?: { WebApp?: { ready(): void; expand(): void } } };
w.Telegram?.WebApp?.ready();
w.Telegram?.WebApp?.expand();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <CasinoApp />
  </StrictMode>,
);
