import type { SharedText } from "./types";
import { bytes, required } from "./ui";

export function createClipboard(refresh: () => Promise<void>, expire: () => void) {
  const clipboard = required("#clipboard");
  const draft = required<HTMLTextAreaElement>("#clipDraft");
  const received = required<HTMLTextAreaElement>("#clipText");
  const clipStatus = required("#clipStatus");
  const sendText = required<HTMLButtonElement>("#clipSend");
  const clearText = required<HTMLButtonElement>("#clipClear");
  let shared: SharedText | null = null;
  let sending = false;

  function validateDraft(): void {
    const tooLarge = shared && new TextEncoder().encode(draft.value).length > shared.limit;
    sendText.disabled = sending || !shared || !draft.value || !!tooLarge;
    clearText.disabled = sending;
    if (tooLarge && shared) clipStatus.textContent = "Limit is " + bytes(shared.limit);
  }

  function showClipboard(next: SharedText | null): void {
    clipboard.hidden = !next && !draft.value;
    required("#clipRefresh").hidden = !next;
    if (shared?.revision !== next?.revision) {
      received.value = next?.text ?? "";
      required("#clipReceived").hidden = !received.value;
      clipStatus.textContent = received.value ? "Shared text updated" : "";
    }
    shared = next;
    validateDraft();
  }

  async function publishText(clear: boolean): Promise<void> {
    if (!shared || sending) return;
    const body = clear ? undefined : draft.value;
    sending = true;
    validateDraft();
    try {
      const response = await fetch("_app/clipboard", {
        method: clear ? "DELETE" : "PUT",
        headers: { "If-Match": '"' + shared.revision + '"' },
        body,
      });
      if (!shared) return;
      if (response.status === 410) return expire();
      if (response.status === 412) {
        await refresh();
        clipStatus.textContent = "Another device changed the text. Review it and try again.";
        return;
      }
      if (!response.ok) throw new Error();
      if (draft.value === body) draft.value = "";
      await refresh();
      clipStatus.textContent = clear ? "Shared text cleared" : "Text sent";
    } catch {
      clipStatus.textContent = "Couldn’t update shared text. Refresh and try again.";
    } finally {
      sending = false;
      validateDraft();
    }
  }

  draft.oninput = () => {
    clipStatus.textContent = "";
    validateDraft();
  };
  sendText.onclick = () => publishText(false);
  clearText.onclick = () => publishText(true);
  required("#clipRefresh").onclick = refresh;
  required("#clipCopy").onclick = async () => {
    try {
      await navigator.clipboard.writeText(received.value);
      clipStatus.textContent = "Copied";
    } catch {
      // LAN HTTP and restrictive browser permissions can disable the clipboard API.
      received.focus();
      received.select();
      clipStatus.textContent = "Text selected. Use your device’s Copy command.";
    }
  };

  return showClipboard;
}
