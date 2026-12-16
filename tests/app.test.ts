import { readFileSync } from "node:fs";
import { afterEach, beforeEach, expect, test, vi } from "vitest";

const html = readFileSync("mydrop/web/index.html", "utf8");
const fetchList = vi.fn<typeof fetch>();
const sample = { name: "<img> #猫.txt", size: 1_500_000, modified: 1700000000 };
const listing = (files: typeof sample[] = [], maxBytes: number | null = null, refresh = 0) =>
  Response.json({ files, maxBytes, refresh, parallel: 1, chunkBytes: 1024, mode: "both" });

function element<T extends HTMLElement = HTMLElement>(selector: string): T {
  const node = document.querySelector<T>(selector);
  if (!node) throw new Error("Missing element " + selector);
  return node;
}

// Drive the actual queue one response at a time with a controllable transport.
class Upload {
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

function select(...files: File[]) {
  const input = element<HTMLInputElement>("#picker");
  Object.defineProperty(input, "files", { configurable: true, value: files });
  input.dispatchEvent(new Event("change"));
}

function drop(files: File[]) {
  const event = new Event("drop", { cancelable: true });
  Object.defineProperty(event, "dataTransfer", { value: { files } });
  element("#drop").dispatchEvent(event);
  expect(event.defaultPrevented).toBe(true);
}

const settle = () => vi.advanceTimersByTimeAsync(0);

beforeEach(async () => {
  vi.resetModules();
  vi.useFakeTimers();
  document.body.innerHTML = new DOMParser().parseFromString(html, "text/html").body.innerHTML;
  vi.stubGlobal("fetch", fetchList.mockReset().mockImplementation(async () => listing()));
  vi.stubGlobal("XMLHttpRequest", Upload);
  Upload.requests = [];
  // Keep module-level listeners scoped to this test's page.
  const controller = new AbortController();
  for (const target of [window, document]) {
    const listen = target.addEventListener.bind(target);
    vi.spyOn(target, "addEventListener").mockImplementation((type, callback) =>
      listen(type, callback, { signal: controller.signal }));
  }
  await import("../static/app");
  await settle();
  return () => controller.abort();
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test("renders text safely, encodes download names and preserves unchanged links", async () => {
  expect(element("#message").textContent).toContain("No shared files");
  fetchList.mockImplementation(async () => listing([sample]));
  element("#refresh").click();
  await settle();
  const link = element("#files a");
  expect(link.getAttribute("href")).toBe(encodeURIComponent(sample.name));
  expect(link.querySelector("img")).toBeNull();
  expect(element("#files b").textContent).toBe(sample.name);
  expect(element("#files small").textContent).toContain("MB");
  expect(element("#count").textContent).toBe("1");
  expect(element("#message").hidden).toBe(true);
  element("#refresh").click();
  await settle();
  expect(element("#files a")).toBe(link);
});

test("recovers from a failed refresh and ignores superseded responses", async () => {
  fetchList.mockResolvedValueOnce(new Response(null, { status: 500 }));
  element("#refresh").click();
  await settle();
  expect(element("#connection").textContent).toBe("Offline");
  expect(element("#message").hidden).toBe(false);
  const slow = Promise.withResolvers<Response>();
  fetchList.mockReturnValueOnce(slow.promise).mockResolvedValueOnce(listing([sample]));
  element("#refresh").click();
  window.dispatchEvent(new Event("online"));
  await settle();
  expect(element("#connection").textContent).toBe("Connected");
  slow.resolve(listing());
  await settle();
  expect(element("#files b").textContent).toBe(sample.name);
});

test("polls at the configured interval only while visible", async () => {
  const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(false);
  fetchList.mockImplementation(async () => listing([], null, 2));
  element("#refresh").click();
  await settle();
  fetchList.mockClear();
  await vi.advanceTimersByTimeAsync(1999);
  expect(fetchList).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1);
  expect(fetchList).toHaveBeenCalledOnce();
  hidden.mockReturnValue(true);
  document.dispatchEvent(new Event("visibilitychange"));
  await vi.advanceTimersByTimeAsync(4000);
  expect(fetchList).toHaveBeenCalledOnce();
  hidden.mockReturnValue(false);
  document.dispatchEvent(new Event("visibilitychange"));
  await settle();
  expect(fetchList).toHaveBeenCalledTimes(2);
});

test("keeps processing after a failure and retries only the failed file", async () => {
  const first = new File(["first"], sample.name);
  const second = new File(["second"], "second.txt");
  select(first, second);
  await settle();
  expect(Upload.requests).toHaveLength(1);
  const request = Upload.requests[0]!;
  expect(request.open).toHaveBeenCalledWith("PUT", encodeURIComponent(first.name));
  request.finish(507);
  await settle();
  expect(element(".failed").textContent).toContain("Insufficient space");
  expect(Upload.requests[1]!.send).toHaveBeenCalledWith(second);
  Upload.requests[1]!.finish(201);
  await settle();
  element(".failed button").click();
  await settle();
  expect(Upload.requests[2]!.send).toHaveBeenCalledWith(first);
  Upload.requests[2]!.finish(201);
  await settle();
  expect(Upload.requests).toHaveLength(3);
  expect(element("#transfers").hidden).toBe(true);
  expect(element("#queue").childElementCount).toBe(0);
});

test("drop highlights the target and enforces the advertised limit", async () => {
  fetchList.mockResolvedValueOnce(listing([], 3));
  element("#refresh").click();
  await settle();
  expect(element("#limit").textContent).toContain("3 B");
  const zone = element("#drop");
  zone.dispatchEvent(new Event("dragover"));
  expect(zone.classList.contains("active")).toBe(true);
  zone.dispatchEvent(new Event("dragleave"));
  expect(zone.classList.contains("active")).toBe(false);
  drop([new File(["1234"], "large"), new File(["123"], "fits")]);
  await settle();
  expect(element(".failed").textContent).toContain("Exceeds");
  expect(Upload.requests).toHaveLength(1);
  expect(Upload.requests[0]!.open).toHaveBeenCalledWith("PUT", "fits");
  Upload.requests[0]!.finish(201);
  await settle();
  element(".failed button:last-child").click();
  expect(element("#transfers").hidden).toBe(true);
});

test.each([
  [0, "Connection lost"], [404, "expired link"], [408, "timed out"],
  [413, "too large"], [500, "HTTP 500"],
] as const)("explains upload failure %i", async (status, reason) => {
  select(new File([], "empty"));
  await settle();
  Upload.requests[0]!.finish(status);
  await settle();
  expect(element(".failed").textContent).toContain(reason);
});

test("reports progress, throughput and time left only for measurable transfers", async () => {
  select(new File(["1234567890"], "data"));
  await settle();
  const request = Upload.requests[0]!;
  const progress = element<HTMLProgressElement>("progress");
  request.upload.onprogress(new ProgressEvent("progress"));
  expect(progress.value).toBe(0);
  request.upload.onprogress(new ProgressEvent("progress", {
    lengthComputable: true, loaded: 1, total: 10,
  }));
  expect(element("#queue small").textContent).toBe("10%");
  await vi.advanceTimersByTimeAsync(1000);
  request.upload.onprogress(new ProgressEvent("progress", {
    lengthComputable: true, loaded: 5, total: 10,
  }));
  expect(progress.value).toBe(0.5);
  expect(element("#queue small").textContent).toBe("50% · 5 B/s · 1s left");
  request.finish(201);
  await settle();
  expect(element("#transfers").hidden).toBe(true);
});

test("a cancelled refresh cannot mark a newer connection offline", async () => {
  fetchList.mockImplementationOnce((_url, init) => new Promise((_resolve, reject) => {
    init?.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
  }));
  element("#refresh").click();
  element("#refresh").click();
  await settle();
  expect(element("#connection").textContent).toBe("Connected");
  expect(element("#message").textContent).toBe("No shared files yet");
});

test("empty picker and drop events do not start transfers", async () => {
  const input = element<HTMLInputElement>("#picker");
  Object.defineProperty(input, "files", { configurable: true, value: null });
  input.dispatchEvent(new Event("change"));
  element("#drop").dispatchEvent(new Event("drop"));
  await settle();
  expect(Upload.requests).toHaveLength(0);
  expect(element("#transfers").hidden).toBe(true);
});

test("uploads chunks in parallel across files and retries at the verified offset", async () => {
  fetchList.mockImplementation(async () => Response.json({
    files: [], maxBytes: null, refresh: 0, parallel: 2, chunkBytes: 3, folders: true, mode: "receive",
  }));
  element("#refresh").click();
  await settle();
  element("#folderButton").click();
  expect(element("#library").hidden).toBe(true);
  const file = new File(["abcdef"], "photo");
  Object.defineProperty(file, "webkitRelativePath", { value: "album/photo" });
  select(file, new File(["a"], "second"));
  await settle();
  expect(Upload.requests).toHaveLength(2);
  const first = Upload.requests[0]!;
  expect(first.open).toHaveBeenCalledWith("PUT", "album%2Fphoto");
  expect(first.setRequestHeader).toHaveBeenCalledWith("Upload-SHA256",
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
  first.getResponseHeader.mockReturnValue("3");
  first.finish(204);
  Upload.requests[1]!.finish(201);
  await settle();
  Upload.requests[2]!.finish(0);
  await settle();
  element(".failed button").click();
  await settle();
  const retry = Upload.requests[3]!;
  expect(retry.setRequestHeader).toHaveBeenCalledWith("Upload-Offset", "3");
  expect(retry.setRequestHeader.mock.calls[0]).toEqual(first.setRequestHeader.mock.calls[0]);
  retry.getResponseHeader.mockReturnValue("album/photo%20(1)");
  retry.finish(201);
  await settle();
  expect(element("#history").textContent).toContain("album/photo (1)");
});

test("cancel stops active and queued uploads and requests cleanup", async () => {
  select(new File(["a"], "one"), new File(["b"], "two"));
  await settle();
  element("#queue li:last-child button").click();
  element("#queue button").click();
  await settle();
  expect(Upload.requests).toHaveLength(1);
  expect(element("#transfers").hidden).toBe(true);
  expect(fetchList).toHaveBeenCalledWith("_app/partial", expect.objectContaining({method: "DELETE"}));
});

test("expired sessions stop refreshing", async () => {
  fetchList.mockResolvedValueOnce(new Response(null, {status: 410}));
  element("#refresh").click();
  await settle();
  expect(element("#connection").textContent).toBe("Expired");
});

test("rejects a stale acknowledgement", async () => {
  select(new File(["a"], "one"));
  await settle();
  Upload.requests[0]!.finish(204);
  await settle();
  expect(element(".failed").textContent).toContain("Invalid upload offset");
});

test("searches, sorts, pages and previews media without fetching everything", async () => {
  const files = Array.from({length: 52}, (_, i) => ({
    name: "photo" + i, size: i, modified: i, preview: i === 51 ? "video/mp4" : "image/png",
  }));
  fetchList.mockResolvedValueOnce(Response.json({files, refresh: 0, mode: "send"}));
  element("#refresh").click();
  await settle();
  expect(document.querySelectorAll("#files li")).toHaveLength(50);
  element("#more").click();
  expect(document.querySelectorAll("#files li")).toHaveLength(52);
  const sort = element<HTMLSelectElement>("#sort");
  sort.value = "name";
  sort.dispatchEvent(new Event("change"));
  expect(element("#files b").textContent).toBe("photo0");
  const dialog = element<HTMLDialogElement>("#preview");
  dialog.showModal = vi.fn();
  element("#files button").click();
  expect(element("#media img").getAttribute("src")).toBe("photo0?preview");
  sort.value = "size";
  sort.dispatchEvent(new Event("change"));
  element("#files button").click();
  expect(element<HTMLVideoElement>("video").controls).toBe(true);
  dialog.dispatchEvent(new Event("close"));
  expect(element("#media").children.length).toBe(0);
  const search = element<HTMLInputElement>("#search");
  search.value = "none";
  search.dispatchEvent(new Event("input"));
  expect(element("#message").textContent).toBe("No matching files");
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  element("#theme").click();
  expect(document.documentElement.style.colorScheme).toBe("dark");
  element("#theme").click();
  expect(document.documentElement.style.colorScheme).toBe("light");
});

test("live changes request fresh data and a broken stream falls back to a timer", async () => {
  const stream = { onmessage: vi.fn(), onerror: vi.fn(), close: vi.fn() };
  vi.stubGlobal("EventSource", class { constructor() { return stream; } });
  fetchList.mockImplementation(async () => listing([sample], null, 1));
  element("#refresh").click();
  await settle();
  fetchList.mockClear();
  stream.onmessage({data: "3"});
  await settle();
  expect(fetchList).toHaveBeenCalledOnce();
  stream.onerror();
  expect(stream.close).toHaveBeenCalledOnce();
  await vi.advanceTimersByTimeAsync(1000);
  expect(fetchList).toHaveBeenCalledTimes(2);
});

function clipboardListing(text: string, revision: number): Response {
  return Response.json({files: [], mode: "both", refresh: 0, clipboard: {text, revision, limit: 32}});
}

function typeDraft(value: string): void {
  const draft = element<HTMLTextAreaElement>("#clipDraft");
  draft.value = value;
  draft.dispatchEvent(new Event("input"));
}

test("shares plain text explicitly and preserves drafts during remote changes", async () => {
  fetchList.mockResolvedValueOnce(clipboardListing("", 0));
  element("#refresh").click();
  await settle();
  expect(element("#clipboard").hidden).toBe(false);
  typeDraft("📎".repeat(9));
  expect(element<HTMLButtonElement>("#clipSend").disabled).toBe(true);
  expect(element("#clipStatus").textContent).toContain("Limit");
  const text = "<b>hi</b>\n  world";
  typeDraft(text);
  fetchList.mockResolvedValueOnce(new Response(null, {status: 204}))
    .mockResolvedValueOnce(clipboardListing(text, 1));
  element("#clipSend").click();
  await settle();
  expect(fetchList).toHaveBeenCalledWith("_app/clipboard", {
    method: "PUT", headers: {"If-Match": '"0"'}, body: text,
  });
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("");
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe(text);
  typeDraft("private draft");
  fetchList.mockResolvedValueOnce(new Response(null, {status: 412}))
    .mockResolvedValueOnce(clipboardListing("newer", 2));
  element("#clipClear").click();
  await settle();
  expect(element("#clipStatus").textContent).toContain("Another device");
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe("newer");
  fetchList.mockResolvedValueOnce(new Response(null, {status: 204}))
    .mockResolvedValueOnce(clipboardListing("", 3));
  element("#clipClear").click();
  await settle();
  expect(element("#clipReceived").hidden).toBe(true);
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("private draft");
  fetchList.mockResolvedValueOnce(new Response(null, {status: 500}));
  element("#clipSend").click();
  await settle();
  expect(element("#clipStatus").textContent).toContain("try again");
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("private draft");
});

test("copy requires a click and selects the text when clipboard access is denied", async () => {
  const writeText = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("denied"));
  vi.stubGlobal("navigator", {clipboard: {writeText}});
  fetchList.mockResolvedValueOnce(clipboardListing("copy me", 1));
  element("#clipRefresh").click();
  await settle();
  expect(writeText).not.toHaveBeenCalled();
  element("#clipCopy").click();
  await settle();
  expect(writeText).toHaveBeenCalledWith("copy me");
  expect(element("#clipStatus").textContent).toBe("Copied");
  element("#clipCopy").click();
  await settle();
  expect(element<HTMLTextAreaElement>("#clipText").selectionEnd).toBe(7);
  expect(element("#clipStatus").textContent).toContain("Text selected");
  fetchList.mockResolvedValueOnce(new Response(null, {status: 410}));
  element("#clipRefresh").click();
  await settle();
  expect(element("#clipboard").hidden).toBe(true);
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe("");
});
