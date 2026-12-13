import { createJob, discard, upload, type Job } from "./transfer";

function required<T extends Element = HTMLElement>(selector: string, root: ParentNode = document): T {
  const node = root.querySelector<T>(selector);
  if (!node) throw new Error("Missing page element " + selector);
  return node;
}

interface SharedFile {
  name: string;
  size: number;
  modified: number;
  preview?: string;
}

interface Listing {
  files: SharedFile[];
  mode: "send" | "receive" | "both";
  parallel: number;
  chunkBytes: number;
  folders: boolean;
  maxBytes: number | null;
  refresh: number;
}

const picker = required<HTMLInputElement>("#picker");
const drop = required<HTMLElement>("#drop");
const queue = required<HTMLUListElement>("#queue");
const transfers = required<HTMLElement>("#transfers");
const files = required<HTMLUListElement>("#files");
const item = required<HTMLTemplateElement>("#item");
const message = required<HTMLElement>("#message");
const connection = required<HTMLElement>("#connection");
const limit = required<HTMLElement>("#limit");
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
  required("#count").textContent = number.format(list.length);
}

let lastList: string | undefined;
let maxBytes: number | null = null;
let refreshSeconds = 5;
let settings: Listing;
const folder = required<HTMLInputElement>("#folder");
const historyList = required("#history");
let timer: number | undefined;
let pending: AbortController | undefined;

async function refresh(): Promise<void> {
  window.clearTimeout(timer);
  pending?.abort();
  const controller = new AbortController();
  pending = controller;
  try {
    const response = await fetch("_app/files", { signal: controller.signal });
    if (response.status === 410) {
      refreshSeconds = 0;
      connection.textContent = "Expired";
      connection.className = "offline";
      return;
    }
    if (!response.ok) throw new Error(response.statusText);
    const data: Listing = await response.json();
    if (controller.signal.aborted) return;
    settings = data;
    refreshSeconds = data.refresh;
    drop.hidden = data.mode === "send";
    required("#folderButton").hidden = !data.folders || drop.hidden;
    required("#library").hidden = data.mode === "receive";
    pump();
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

const waiting: Array<() => Promise<void>> = [];
let active = 0;

function pump(): void {
  while (settings && active < settings.parallel && waiting.length) {
    const task = waiting.shift()!;
    active++;
    void task().finally(() => {
      active--;
      pump();
    });
  }
}

function button(text: string, action: () => void): HTMLButtonElement {
  const control = document.createElement("button");
  control.textContent = text;
  control.onclick = action;
  return control;
}

function enqueue(file: File, row = document.createElement("li"), job: Job = createJob(file)): void {
  const info = document.createElement("span");
  info.className = "info";
  const name = document.createElement("b");
  name.dir = "auto";
  name.textContent = file.webkitRelativePath || file.name;
  const status = document.createElement("small");
  status.textContent = "Waiting";
  const progress = document.createElement("progress");
  progress.value = 0;
  progress.setAttribute("aria-label", file.name);
  info.append(name, status, progress);
  const controller = new AbortController();
  function remove(): void {
    row.remove();
    transfers.hidden = !queue.childElementCount;
  }
  const cancel = button("Cancel", () => {
    controller.abort();
    discard(job);
    remove();
  });
  row.replaceChildren(info, cancel);
  row.classList.remove("failed");
  queue.append(row);
  transfers.hidden = false;

  waiting.push(async () => {
    if (controller.signal.aborted) return;
    status.textContent = "Uploading…";
    const start = performance.now();
    const initial = job.offset;
    try {
      if (maxBytes !== null && file.size > maxBytes) throw new Error("Exceeds the " + bytes(maxBytes) + " limit");
      const saved = await upload(job, settings.chunkBytes, controller.signal, loaded => {
        progress.value = loaded / file.size;
        const speed = (loaded - initial) * 1000 / (performance.now() - start);
        status.textContent = Math.floor(progress.value * 100) + "%";
        if (speed > 0 && Number.isFinite(speed)) {
          status.textContent += " · " + bytes(speed) + "/s · " + Math.ceil((file.size - loaded) / speed) + "s left";
        }
      });
      const entry = document.createElement("li");
      entry.textContent = saved + " · " + bytes(file.size);
      historyList.prepend(entry);
      required("#completed").hidden = false;
      remove();
      void refresh();
    } catch (error) {
      if (controller.signal.aborted) return;
      cancel.remove();
      progress.remove();
      row.classList.add("failed");
      status.textContent = error instanceof Error ? error.message : "Upload failed";
      row.append(button("Retry", () => enqueue(file, row, job)), button("Dismiss", () => {
        discard(job);
        remove();
      }));
    }
  });
  pump();
}

for (const input of [picker, folder]) {
  input.onchange = () => {
    for (const file of input.files ?? []) enqueue(file);
    input.value = "";
  };
}
required("#folderButton").onclick = () => folder.click();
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
required<HTMLButtonElement>("#refresh").onclick = refresh;
document.addEventListener("visibilitychange", () => {
  if (document.hidden) window.clearTimeout(timer);
  else void refresh();
});
window.addEventListener("online", refresh);
void refresh();
