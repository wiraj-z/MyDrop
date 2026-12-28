import { createJob, discard, upload, type Job } from "./transfer";

import type { Listing } from "./types";
import { button, bytes, required } from "./ui";

export function createUploads(refresh: () => Promise<void>) {
  const picker = required<HTMLInputElement>("#picker");
  const drop = required<HTMLElement>("#drop");
  const queue = required<HTMLUListElement>("#queue");
  const transfers = required<HTMLElement>("#transfers");
  const limit = required<HTMLElement>("#limit");
  const defaultHint = limit.textContent;
  const folder = required<HTMLInputElement>("#folder");
  const historyList = required("#history");

  let parallel = 0;
  let chunkBytes: number;
  let maxBytes: number | null = null;
  const waiting: Array<() => Promise<void>> = [];
  let active = 0;

  function pump(): void {
    while (active < parallel && waiting.length) {
      const task = waiting.shift()!;
      active++;
      void task().finally(() => {
        active--;
        pump();
      });
    }
  }

  function enqueue(
    file: File,
    row = document.createElement("li"),
    job: Job = createJob(file),
  ): void {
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
        if (maxBytes !== null && file.size > maxBytes)
          throw new Error("Exceeds the " + bytes(maxBytes) + " limit");
        const saved = await upload(job, chunkBytes, controller.signal, (loaded) => {
          if (loaded === file.size) {
            progress.value = 1;
            status.textContent = "Waiting for save confirmation…";
            return;
          }
          progress.value = loaded / file.size;
          const speed = ((loaded - initial) * 1000) / (performance.now() - start);
          status.textContent = Math.floor(progress.value * 100) + "%";
          if (speed > 0 && Number.isFinite(speed)) {
            status.textContent +=
              " · " + bytes(speed) + "/s · " + Math.ceil((file.size - loaded) / speed) + "s left";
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
        row.append(
          button("Retry", () => enqueue(file, row, job)),
          button("Dismiss", () => {
            discard(job);
            remove();
          }),
        );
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
  drop.ondragover = (event) => {
    event.preventDefault();
    drop.classList.add("active");
  };
  drop.ondragleave = () => drop.classList.remove("active");
  drop.ondrop = (event) => {
    event.preventDefault();
    drop.classList.remove("active");
    for (const file of event.dataTransfer?.files ?? []) enqueue(file);
  };

  return (data: Listing) => {
    parallel = data.parallel;
    chunkBytes = data.chunkBytes;
    maxBytes = data.maxBytes;
    drop.hidden = data.mode === "send";
    required("#folderButton").hidden = !data.folders || drop.hidden;
    limit.textContent = maxBytes === null ? defaultHint : "Up to " + bytes(maxBytes) + " per file";
    pump();
  };
}
