interface SharedFile {
  name: string;
  size: number;
  modified: number;
}

interface Listing {
  files: SharedFile[];
  maxBytes: number | null;
  refresh: number;
}

const picker = document.querySelector<HTMLInputElement>("#picker")!;
const drop = document.querySelector<HTMLElement>("#drop")!;
const queue = document.querySelector<HTMLUListElement>("#queue")!;
const transfers = document.querySelector<HTMLElement>("#transfers")!;
const files = document.querySelector<HTMLUListElement>("#files")!;
const item = document.querySelector<HTMLTemplateElement>("#item")!;
const message = document.querySelector<HTMLElement>("#message")!;
const connection = document.querySelector<HTMLElement>("#connection")!;
const limit = document.querySelector<HTMLElement>("#limit")!;
const defaultHint = limit.textContent;
const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });

function bytes(value: number): string {
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let index = 0;
  while (value >= 1000 && index < units.length - 1) {
    index++;
    value /= 1000;
  }
  return number.format(value) + " " + units[index];
}

function render(list: SharedFile[]): void {
  const fragment = document.createDocumentFragment();
  for (const file of list) {
    const row = item.content.cloneNode(true) as DocumentFragment;
    row.querySelector("a")!.href = encodeURIComponent(file.name);
    row.querySelector("b")!.textContent = file.name;
    row.querySelector("small")!.textContent = bytes(file.size) + " · " + date.format(file.modified * 1000);
    fragment.append(row);
  }
  files.replaceChildren(fragment);
  document.querySelector("#count")!.textContent = number.format(list.length);
}

let lastList: string | undefined;
let maxBytes: number | null = null;
let refreshSeconds = 0;
let timer: number | undefined;
let pending: AbortController | undefined;

async function refresh(): Promise<void> {
  window.clearTimeout(timer);
  pending?.abort();
  const controller = new AbortController();
  pending = controller;
  try {
    const response = await fetch("_app/files", { signal: controller.signal });
    if (!response.ok) throw new Error(response.statusText);
    const data: Listing = await response.json();
    if (controller.signal.aborted) return;
    refreshSeconds = data.refresh;
    maxBytes = data.maxBytes;
    limit.textContent = maxBytes === null ? defaultHint : "Up to " + bytes(maxBytes) + " per file";
    const snapshot = JSON.stringify(data.files);
    if (lastList !== snapshot) render(data.files);
    lastList = snapshot;
    message.hidden = data.files.length !== 0;
    message.textContent = "No shared files yet";
    connection.textContent = "Connected";
    connection.className = "online";
  } catch {
    if (controller.signal.aborted) return;
    connection.textContent = "Offline";
    connection.className = "offline";
    message.hidden = false;
    message.textContent = "Couldn’t update the list. Check your Wi-Fi and refresh.";
  } finally {
    if (!controller.signal.aborted && refreshSeconds > 0 && !document.hidden) {
      timer = window.setTimeout(refresh, refreshSeconds * 1000);
    }
  }
}

function upload(file: File, progress: HTMLProgressElement, status: HTMLElement): Promise<void> {
  return new Promise((resolve, reject) => {
    if (maxBytes !== null && file.size > maxBytes) {
      reject(new Error("Exceeds the " + bytes(maxBytes) + " limit"));
      return;
    }
    const request = new XMLHttpRequest();
    request.open("PUT", encodeURIComponent(file.name));
    const start = performance.now();
    request.upload.onprogress = event => {
      if (!event.lengthComputable || !event.total) return;
      progress.value = event.loaded / event.total;
      const seconds = (performance.now() - start) / 1000;
      const speed = event.loaded / seconds;
      status.textContent = Math.floor(progress.value * 100) + "%";
      if (speed > 0 && Number.isFinite(speed)) {
        const remaining = Math.ceil((event.total - event.loaded) / speed);
        status.textContent += " · " + bytes(speed) + "/s · " + remaining + "s left";
      }
    };
    request.onload = () => {
      if (request.status === 201) return resolve();
      const errors: Record<number, string> = {
        404: "Invalid filename or expired link",
        408: "Transfer timed out",
        413: "File too large",
        507: "Insufficient space on the receiving device",
      };
      reject(new Error(errors[request.status] ?? "Upload failed (HTTP " + request.status + ")"));
    };
    request.onerror = () => reject(new Error("Connection lost"));
    request.send(file);
  });
}

// A failed row retains its File for retry. Completed rows release their references.
let tail = Promise.resolve();

function enqueue(file: File, row = document.createElement("li")): void {
  const info = document.createElement("span");
  info.className = "info";
  const name = document.createElement("b");
  name.dir = "auto";
  name.textContent = file.name;
  const status = document.createElement("small");
  status.textContent = "Waiting";
  const progress = document.createElement("progress");
  progress.value = 0;
  progress.setAttribute("aria-label", file.name);
  info.append(name, status, progress);
  row.replaceChildren(info);
  row.classList.remove("failed");
  queue.append(row);
  transfers.hidden = false;

  tail = tail.then(async () => {
    status.textContent = "Uploading…";
    try {
      await upload(file, progress, status);
      row.remove();
      transfers.hidden = !queue.childElementCount;
      void refresh();
    } catch (error) {
      progress.remove();
      row.classList.add("failed");
      status.textContent = error instanceof Error ? error.message : "Upload failed";
      const retry = document.createElement("button");
      retry.textContent = "Retry";
      retry.onclick = () => enqueue(file, row);
      const dismiss = document.createElement("button");
      dismiss.textContent = "Dismiss";
      dismiss.onclick = () => {
        row.remove();
        transfers.hidden = !queue.childElementCount;
      };
      row.append(retry, dismiss);
    }
  });
}

picker.onchange = () => {
  for (const file of picker.files ?? []) enqueue(file);
  picker.value = "";
};
drop.ondragover = event => {
  event.preventDefault();
  drop.classList.add("active");
};
drop.ondragleave = () => drop.classList.remove("active");
drop.ondrop = event => {
  event.preventDefault();
  drop.classList.remove("active");
  for (const file of event.dataTransfer?.files ?? []) enqueue(file);
};
document.querySelector<HTMLButtonElement>("#refresh")!.onclick = refresh;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) window.clearTimeout(timer);
  else void refresh();
});
window.addEventListener("online", refresh);
void refresh();
