/**
 * Інструмент: Claude
 * Застосування: Точка входу React-застосунку (Vite + createRoot).
 * Верифікація: Перевірено типи й продакшн-білд (vite build).
 * Використання ШІ: Claude Code — реєстрація Service Worker (public/sw.js) лише
 * у продакшн-збірці, щоб кеш не заважав dev-серверу Vite.
 */

import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import "./styles.css";

if (import.meta.env.PROD && "serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch((err: unknown) => {
      console.warn("Service Worker не зареєстровано", err);
    });
  });
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);
