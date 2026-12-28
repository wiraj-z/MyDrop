import { expect, test, vi } from "vitest";
import { Upload, drop, element, fetchList, listing, sample, select, settle } from "./support";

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
  [0, "Save unconfirmed"],
  [503, "Receiver busy"],
  [409, "Check the receiver"],
  [404, "expired link"],
  [408, "timed out"],
  [413, "too large"],
  [500, "HTTP 500"],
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
  request.upload.onprogress(
    new ProgressEvent("progress", {
      lengthComputable: true,
      loaded: 1,
      total: 10,
    }),
  );
  expect(element("#queue small").textContent).toBe("10%");
  await vi.advanceTimersByTimeAsync(1000);
  request.upload.onprogress(
    new ProgressEvent("progress", {
      lengthComputable: true,
      loaded: 5,
      total: 10,
    }),
  );
  expect(progress.value).toBe(0.5);
  expect(element("#queue small").textContent).toBe("50% · 5 B/s · 1s left");
  request.upload.onprogress(
    new ProgressEvent("progress", { lengthComputable: true, loaded: 10, total: 10 }),
  );
  expect(element("#queue small").textContent).toContain("Waiting for save confirmation");
  request.finish(201);
  await settle();
  expect(element("#transfers").hidden).toBe(true);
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
  fetchList.mockImplementation(async () =>
    Response.json({
      files: [],
      maxBytes: null,
      refresh: 0,
      parallel: 2,
      chunkBytes: 3,
      folders: true,
      mode: "receive",
    }),
  );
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
  expect(first.setRequestHeader).toHaveBeenCalledWith(
    "Upload-SHA256",
    "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
  );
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
  retry.getResponseHeader.mockImplementation((name) =>
    name === "Location" ? "album/photo%20(1)" : "6",
  );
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
  expect(fetchList).toHaveBeenCalledWith(
    "_app/partial",
    expect.objectContaining({ method: "DELETE" }),
  );
});

test("rejects a stale acknowledgement", async () => {
  select(new File(["a"], "one"));
  await settle();
  Upload.requests[0]!.finish(204);
  await settle();
  expect(element(".failed").textContent).toContain("Invalid upload offset");
});

test.each([null, "bad%", "wrong-offset"])("never confirms an invalid receipt %s", async (value) => {
  select(new File([], "zero"));
  await settle();
  const request = Upload.requests[0]!;
  request.upload.onload();
  request.getResponseHeader.mockImplementation((name) =>
    name === "Location" ? value : value === "wrong-offset" ? "1" : "0",
  );
  request.finish(201);
  await settle();
  expect(element("#history").childElementCount).toBe(0);
  expect(element(".failed").textContent).toContain("Save unconfirmed");
  element(".failed button").click();
  await settle();
  const retry = Upload.requests[1]!;
  expect(retry.setRequestHeader.mock.calls[0]).toEqual(request.setRequestHeader.mock.calls[0]);
  retry.finish(201);
  await settle();
  expect(element("#history").childElementCount).toBe(1);
});

test("an expired upload stops retries, queued work and future drops", async () => {
  select(new File(["a"], "old"), new File(["b"], "busy"), new File(["c"], "queued"));
  await settle();
  Upload.requests[0]!.finish(503);
  await settle();
  const retry = element(".failed button");
  Upload.requests[1]!.finish(410);
  await settle();
  expect(element("#queue").querySelector("button")).toBeNull();
  expect(element("#queue").textContent).toContain("Not sent");
  expect(element("#drop").hidden).toBe(true);
  expect(element("#expired").hidden).toBe(false);
  retry.click();
  drop([new File([], "empty")]);
  await settle();
  expect(Upload.requests).toHaveLength(2);
});

test("an accepted save can finish after listing expiry", async () => {
  select(new File(["a"], "active"));
  await settle();
  fetchList.mockResolvedValueOnce(new Response(null, { status: 410 }));
  element("#refresh").click();
  await settle();
  fetchList.mockClear();
  Upload.requests[0]!.finish(201);
  window.dispatchEvent(new Event("online"));
  element("#refresh").click();
  await vi.advanceTimersByTimeAsync(10000);
  expect(fetchList).not.toHaveBeenCalled();
  expect(element("#history").textContent).toContain("active");
});

test("stops at the current chunk when a cancellation confirms expiry", async () => {
  select(new File(["x".repeat(1025)], "long"), new File([], "second"));
  await settle();
  const active = Upload.requests[0]!;
  active.upload.onload();
  fetchList.mockResolvedValueOnce(new Response(null, { status: 410 }));
  element("#queue li:last-child button").click();
  await settle();
  active.upload.onprogress(
    new ProgressEvent("progress", { lengthComputable: true, total: 1024, loaded: 1024 }),
  );
  active.getResponseHeader.mockReturnValue("1024");
  active.finish(204);
  await settle();
  expect(Upload.requests).toHaveLength(1);
  expect(element("#connection").textContent).toBe("Expired");
});

test("a lost intermediate reply explains receiver checks without claiming a save", async () => {
  select(new File(["x".repeat(1025)], "long"));
  await settle();
  Upload.requests[0]!.finish(0);
  await settle();
  expect(element(".failed").textContent).toContain("request refused");
  expect(element(".failed").textContent).not.toContain("Save unconfirmed");
  fetchList.mockRejectedValueOnce(new Error("offline"));
  element(".failed button:last-child").click();
  await settle();
  expect(element("#queue").childElementCount).toBe(0);
});

test("late callbacks cannot cancel or discard after expiry", async () => {
  select(new File([], "first"), new File([], "second"));
  await settle();
  Upload.requests[0]!.finish(503);
  await settle();
  const dismiss = element(".failed button:last-child");
  const cancel = element("#queue li:last-child button");
  fetchList.mockResolvedValueOnce(new Response(null, { status: 410 }));
  element("#refresh").click();
  await settle();
  fetchList.mockClear();
  cancel.click();
  dismiss.click();
  await settle();
  expect(fetchList).not.toHaveBeenCalled();
});
