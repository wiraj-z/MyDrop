import { sha256 } from "@noble/hashes/sha2.js";
import { bytesToHex } from "@noble/hashes/utils.js";

export interface Job {
  file: File;
  id: string;
  offset: number;
}

export function createJob(file: File): Job {
  return { file, id: bytesToHex(crypto.getRandomValues(new Uint8Array(16))), offset: 0 };
}

export function discard(job: Job, expire: () => void): void {
  void fetch("_app/partial", { method: "DELETE", headers: { "Upload-Id": job.id } })
    .then((response) => {
      if (response.status === 410) expire();
    })
    .catch(() => {});
}

const errors: Record<number, string> = {
  403: "Permission denied",
  404: "Invalid filename or expired link",
  408: "Transfer timed out",
  409: "Upload no longer matches. Check the receiver before starting over.",
  410: "Session expired",
  413: "File too large",
  422: "Checksum mismatch",
  503: "Receiver busy. Try again shortly.",
  507: "Insufficient space on the receiving device",
};

export async function upload(
  job: Job,
  chunkBytes: number,
  signal: AbortSignal,
  session: AbortSignal,
  expire: () => void,
  progress: (loaded: number) => void,
): Promise<string> {
  const { file, id } = job;
  const unconfirmed = "Save unconfirmed. Retry here to check. Dismiss keeps saved files.";
  const interrupted =
    "Connection interrupted or request refused. Check the receiver’s limits and free space.";
  const path = encodeURIComponent(file.webkitRelativePath || file.name);
  for (;;) {
    signal.throwIfAborted();
    session.throwIfAborted();
    const part = file.size <= chunkBytes ? file : file.slice(job.offset, job.offset + chunkBytes);
    const digest = bytesToHex(sha256(new Uint8Array(await part.arrayBuffer())));
    signal.throwIfAborted();
    session.throwIfAborted();
    const final = job.offset + part.size === file.size;
    const response = await new Promise<XMLHttpRequest>((resolve, reject) => {
      const request = new XMLHttpRequest();
      request.open("PUT", path);
      request.setRequestHeader("Upload-Id", id);
      request.setRequestHeader("Upload-Length", String(file.size));
      request.setRequestHeader("Upload-Offset", String(job.offset));
      request.setRequestHeader("Upload-SHA256", digest);
      request.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total) progress(job.offset + event.loaded);
      };
      request.upload.onload = () => {
        if (final) progress(file.size);
      };
      const abort = () => request.abort();
      signal.addEventListener("abort", abort, { once: true });
      request.onloadend = () => signal.removeEventListener("abort", abort);
      request.onload = () => resolve(request);
      request.onerror = () =>
        reject(new Error(final ? unconfirmed + " " + interrupted : interrupted));
      request.onabort = () => reject(signal.reason);
      request.send(part);
    });
    if (response.status === 410) expire();
    if (response.status === 201) {
      const location = response.getResponseHeader("Location");
      if (final && location && response.getResponseHeader("Upload-Offset") === String(file.size)) {
        try {
          return decodeURIComponent(location);
        } catch {
          // A malformed location is not a usable receipt.
        }
      }
      throw new Error(unconfirmed);
    }
    if (response.status !== 204) {
      throw new Error(errors[response.status] ?? "Upload failed (HTTP " + response.status + ")");
    }
    const next = Number(response.getResponseHeader("Upload-Offset"));
    if (next !== job.offset + part.size || next >= file.size)
      throw new Error("Invalid upload offset. " + unconfirmed);
    job.offset = next;
  }
}
