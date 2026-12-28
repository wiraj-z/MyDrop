import { expect, test, vi } from "vitest";
import { element, fetchList, listing, sample, settle } from "./support";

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

test("ignores a stale expiry after a successful reconnect", async () => {
  const slow = Promise.withResolvers<Response>();
  fetchList.mockReturnValueOnce(slow.promise).mockResolvedValueOnce(listing([sample]));
  element("#refresh").click();
  window.dispatchEvent(new Event("online"));
  await settle();
  slow.resolve(new Response(null, { status: 410 }));
  await settle();
  expect(element("#connection").textContent).toBe("Connected");
  expect(element("#files b").textContent).toBe(sample.name);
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

test("expiry ignores late stream events, pending JSON and stale modal links", async () => {
  const stream = { onmessage: vi.fn(), onerror: vi.fn(), close: vi.fn() };
  vi.stubGlobal(
    "EventSource",
    class {
      constructor() {
        return stream;
      }
    },
  );
  fetchList.mockResolvedValueOnce(listing([sample], null, 1));
  element("#refresh").click();
  await settle();
  const dialog = element<HTMLDialogElement>("#preview");
  dialog.open = true;
  dialog.close = vi.fn();
  const slow = Promise.withResolvers<unknown>();
  const result = listing();
  result.json = () => slow.promise;
  fetchList
    .mockResolvedValueOnce(result)
    .mockResolvedValueOnce(new Response(null, { status: 410 }));
  stream.onmessage({ data: "1" });
  await settle();
  element("#refresh").click();
  await settle();
  slow.resolve({ files: [] });
  stream.onerror();
  await vi.advanceTimersByTimeAsync(10000);
  expect(dialog.close).toHaveBeenCalledOnce();
  expect(element("#archive").hasAttribute("href")).toBe(false);
  expect(element("#connection").textContent).toBe("Expired");
});
