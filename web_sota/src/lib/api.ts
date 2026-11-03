// Same-origin by default (vite proxies /api, /health, /mcp to the backend).
// Absolute backend URL only inside Tauri WebView (no vite proxy there).
declare global {
  interface Window {
    __TAURI__?: unknown;
    __TAURI_INTERNALS__?: unknown;
  }
}

function isTauri(): boolean {
  if (typeof window === "undefined") return false;
  return (
    "__TAURI__" in window ||
    "__TAURI_INTERNALS__" in window ||
    window.location.protocol === "tauri:"
  );
}

export const API_BASE = isTauri() ? "http://127.0.0.1:10991" : "";
