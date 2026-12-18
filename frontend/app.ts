import { createClipboard } from "./clipboard";
import { createLibrary } from "./library";
import type { Listing } from "./types";
import { required } from "./ui";
import { createUploads } from "./uploads";

export function startApp() {
  const library = createLibrary();
  const showClipboard = createClipboard(refresh);
  const updateUploads = createUploads(refresh);
  const connection = required<HTMLElement>("#connection");

  let version: number;
  let refreshSeconds = 5;
  let timer: number | undefined;
  let pending: AbortController | undefined;

  const theme = required("#theme");
  theme.onclick = () => {
    const dark = getComputedStyle(document.documentElement).colorScheme;
    const isDark =
      dark === "dark" || (dark !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.documentElement.style.colorScheme = isDark ? "light" : "dark";
    theme.textContent = isDark ? "Dark mode" : "Light mode";
  };

  let events: EventSource | undefined;
  function disconnect(): void {
    events?.close();
    events = undefined;
  }
  function subscribe(): void {
    if (events || !window.EventSource || !refreshSeconds || document.hidden) return;
    events = new EventSource("_app/events");
    events.onmessage = (event) => {
      if (Number(event.data) !== version) void refresh();
    };
    events.onerror = () => {
      disconnect();
      timer = window.setTimeout(refresh, refreshSeconds * 1000);
    };
  }

  async function refresh(): Promise<void> {
    window.clearTimeout(timer);
    pending?.abort();
    const controller = new AbortController();
    pending = controller;
    try {
      const response = await fetch("_app/files", { signal: controller.signal });
      if (controller.signal.aborted) return;
      if (response.status === 410) {
        disconnect();
        refreshSeconds = 0;
        showClipboard(null);
        connection.textContent = "Expired";
        connection.className = "offline";
        return;
      }
      if (!response.ok) throw new Error(response.statusText);
      const data: Listing = await response.json();
      if (controller.signal.aborted) return;

      version = data.version;
      refreshSeconds = data.refresh;
      showClipboard(data.clipboard);
      updateUploads(data);
      library.update(data);
      subscribe();
      connection.textContent = "Connected";
      connection.className = "online";
    } catch {
      if (controller.signal.aborted) return;
      disconnect();
      connection.textContent = "Offline";
      connection.className = "offline";
      library.showError();
    } finally {
      if (!events && !controller.signal.aborted && refreshSeconds > 0 && !document.hidden) {
        timer = window.setTimeout(refresh, refreshSeconds * 1000);
      }
    }
  }

  function onVisibilityChange() {
    if (document.hidden) {
      disconnect();
      window.clearTimeout(timer);
    } else void refresh();
  }

  required("#refresh").onclick = refresh;
  document.addEventListener("visibilitychange", onVisibilityChange);
  window.addEventListener("online", refresh);
  void refresh();

  return () => {
    document.removeEventListener("visibilitychange", onVisibilityChange);
    window.removeEventListener("online", refresh);
    pending?.abort();
    window.clearTimeout(timer);
    disconnect();
  };
}
