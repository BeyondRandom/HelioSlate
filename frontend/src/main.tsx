import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import packageInfo from "../package.json";
import "./styles.css";
import "./dashboard.css";
import "./typography.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);

if ("serviceWorker" in navigator && window.location.port !== "5173") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register(`/sw.js?v=${packageInfo.version}`, {
      updateViaCache: "none",
    }).catch(() => undefined);
  });
}
