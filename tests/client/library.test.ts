import { expect, test, vi } from "vitest";
import { element, fetchList, listing, sample, settle } from "./support";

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

test("a cancelled refresh cannot mark a newer connection offline", async () => {
  fetchList.mockImplementationOnce(
    (_url, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () =>
          reject(new DOMException("Aborted", "AbortError")),
        );
      }),
  );
  element("#refresh").click();
  element("#refresh").click();
  await settle();
  expect(element("#connection").textContent).toBe("Connected");
  expect(element("#message").textContent).toBe("No shared files yet");
});

test("expired sessions stop refreshing", async () => {
  fetchList.mockResolvedValueOnce(new Response(null, { status: 410 }));
  element("#refresh").click();
  await settle();
  expect(element("#connection").textContent).toBe("Expired");
});

test("searches, sorts, pages and previews media without fetching everything", async () => {
  const files = Array.from({ length: 52 }, (_, i) => ({
    name: "photo" + i,
    size: i,
    modified: i,
    preview: i === 51 ? "video/mp4" : "image/png",
  }));
  fetchList.mockResolvedValueOnce(Response.json({ files, refresh: 0, mode: "send" }));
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
  vi.stubGlobal(
    "EventSource",
    class {
      constructor() {
        return stream;
      }
    },
  );
  fetchList.mockImplementation(async () => listing([sample], null, 1));
  element("#refresh").click();
  await settle();
  fetchList.mockClear();
  stream.onmessage({ data: "3" });
  await settle();
  expect(fetchList).toHaveBeenCalledOnce();
  stream.onerror();
  expect(stream.close).toHaveBeenCalledOnce();
  await vi.advanceTimersByTimeAsync(1000);
  expect(fetchList).toHaveBeenCalledTimes(2);
});
