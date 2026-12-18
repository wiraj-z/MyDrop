import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, vi } from "vitest";

const html = readFileSync("mydrop/web/index.html", "utf8");
export const fetchList = vi.fn<typeof fetch>();
export const sample = { name: "<img> #猫.txt", size: 1_500_000, modified: 1700000000 };
export const listing = (
  files: (typeof sample)[] = [],
  maxBytes: number | null = null,
  refresh = 0,
) => Response.json({ files, maxBytes, refresh, parallel: 1, chunkBytes: 1024, mode: "both" });

export function element<T extends HTMLElement = HTMLElement>(selector: string): T {
  const node = document.querySelector<T>(selector);
  if (!node) throw new Error("Missing element " + selector);
  return node;
}

// Drive the actual queue one response at a time with a controllable transport.
export class Upload {
  static requests: Upload[] = [];
  open = vi.fn();
  setRequestHeader = vi.fn();
  getResponseHeader = vi.fn();
  onabort = () => {};
  onloadend = () => {};
  abort = () => this.onabort();
  upload = { onprogress: (_event: ProgressEvent) => {} };
  onload = () => {};
  onerror = () => {};
  status = 0;
  send = vi.fn((_file: File) => Upload.requests.push(this));

  finish(status: number) {
    this.status = status;
    if (status) this.onload();
    else this.onerror();
    this.onloadend();
  }
}

export function select(...files: File[]) {
  const input = element<HTMLInputElement>("#picker");
  Object.defineProperty(input, "files", { configurable: true, value: files });
  input.dispatchEvent(new Event("change"));
}

export function drop(files: File[]) {
  const event = new Event("drop", { cancelable: true });
  Object.defineProperty(event, "dataTransfer", { value: { files } });
  element("#drop").dispatchEvent(event);
  expect(event.defaultPrevented).toBe(true);
}

export const settle = () => vi.advanceTimersByTimeAsync(0);

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  document.body.innerHTML = new DOMParser().parseFromString(html, "text/html").body.innerHTML;
  vi.stubGlobal(
    "fetch",
    fetchList.mockReset().mockImplementation(async () => listing()),
  );
  vi.stubGlobal("XMLHttpRequest", Upload);
  Upload.requests = [];
  // Keep module-level listeners scoped to this test's page.
  const controller = new AbortController();
  for (const target of [window, document]) {
    const listen = target.addEventListener.bind(target);
    vi.spyOn(target, "addEventListener").mockImplementation((type, callback) =>
      listen(type, callback, { signal: controller.signal }),
    );
  }
  await import("../../static/app");
  await settle();
  return () => controller.abort();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
