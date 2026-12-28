import { expect, test, vi } from "vitest";
import { element, fetchList, settle } from "./support";

function clipboardListing(text: string, revision: number): Response {
  return Response.json({
    files: [],
    mode: "both",
    refresh: 0,
    clipboard: { text, revision, limit: 32 },
  });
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
  fetchList
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(clipboardListing(text, 1));
  element("#clipSend").click();
  await settle();
  expect(fetchList).toHaveBeenCalledWith("_app/clipboard", {
    method: "PUT",
    headers: { "If-Match": '"0"' },
    body: text,
  });
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("");
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe(text);
  typeDraft("private draft");
  fetchList
    .mockResolvedValueOnce(new Response(null, { status: 412 }))
    .mockResolvedValueOnce(clipboardListing("newer", 2));
  element("#clipClear").click();
  await settle();
  expect(element("#clipStatus").textContent).toContain("Another device");
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe("newer");
  fetchList
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(clipboardListing("", 3));
  element("#clipClear").click();
  await settle();
  expect(element("#clipReceived").hidden).toBe(true);
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("private draft");
  fetchList.mockResolvedValueOnce(new Response(null, { status: 500 }));
  element("#clipSend").click();
  await settle();
  expect(element("#clipStatus").textContent).toContain("try again");
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("private draft");
});

test("copy requires a click and selects the text when clipboard access is denied", async () => {
  const writeText = vi
    .fn()
    .mockResolvedValueOnce(undefined)
    .mockRejectedValueOnce(new Error("denied"));
  vi.stubGlobal("navigator", { clipboard: { writeText } });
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
  fetchList.mockResolvedValueOnce(new Response(null, { status: 410 }));
  element("#clipRefresh").click();
  await settle();
  expect(element("#clipboard").hidden).toBe(true);
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe("");
});

test("clipboard expiry preserves local drafts without sending again", async () => {
  fetchList.mockResolvedValueOnce(clipboardListing("remote", 1));
  element("#refresh").click();
  await settle();
  typeDraft("unsent");
  fetchList.mockResolvedValueOnce(new Response(null, { status: 410 }));
  element("#clipSend").click();
  await settle();
  expect(element("#connection").textContent).toBe("Expired");
  expect(element<HTMLTextAreaElement>("#clipDraft").value).toBe("unsent");
  expect(element<HTMLTextAreaElement>("#clipText").value).toBe("");
  expect(element<HTMLButtonElement>("#clipSend").disabled).toBe(true);
});
