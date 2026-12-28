export interface SharedFile {
  name: string;
  size: number;
  modified: number;
  preview: string | null;
}

export interface SharedText {
  text: string;
  limit: number;
  revision: number;
}

export interface Listing {
  archive: string;
  clipboard: SharedText | null;
  version: number;
  files: SharedFile[];
  mode: "send" | "receive" | "both";
  parallel: number;
  chunkBytes: number;
  folders: boolean;
  maxBytes: number | null;
  refresh: number;
}
