import React from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app";
import "./styles.css";

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);

// installable app: the service worker only runs on HTTPS (or localhost) and never in the dev server
if ("serviceWorker" in navigator && import.meta.env.PROD) window.addEventListener("load", () => { navigator.serviceWorker.register("/sw.js").catch(() => { }); });
