import type { Listing, SharedFile } from "./types";
import { button, bytes, number, required } from "./ui";

export function createLibrary() {
  const library = required("#library");
  let entries: SharedFile[] = [];
  let lastList: string | undefined;
  const files = required<HTMLUListElement>("#files");
  const item = required<HTMLTemplateElement>("#item");
  const message = required<HTMLElement>("#message");
  const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
  const search = required<HTMLInputElement>("#search");
  const sort = required<HTMLSelectElement>("#sort");
  const more = required("#more");
  const dialog = required<HTMLDialogElement>("#preview");
  const pageSize = Number(more.dataset.pageSize);
  let visible = pageSize;

  function render(): void {
    const term = search.value.toLocaleLowerCase();
    const list = entries.filter((file) => file.name.toLocaleLowerCase().includes(term));
    if (sort.value === "name") list.sort((a, b) => a.name.localeCompare(b.name));
    if (sort.value === "size") list.sort((a, b) => b.size - a.size);
    const fragment = document.createDocumentFragment();
    for (const file of list.slice(0, visible)) {
      const row = item.content.cloneNode(true) as DocumentFragment;
      const url = encodeURIComponent(file.name);
      required<HTMLAnchorElement>("a", row).href = url;
      required("b", row).textContent = file.name;
      required("small", row).textContent =
        bytes(file.size) + " · " + date.format(file.modified * 1000);
      if (file.preview) {
        const preview = button("Preview", () => {
          const media = document.createElement(
            file.preview?.startsWith("video/") ? "video" : "img",
          );
          if (media instanceof HTMLVideoElement) media.controls = true;
          else media.alt = file.name;
          media.src = url + "?preview";
          required("#media").replaceChildren(media);
          dialog.showModal();
        });
        preview.setAttribute("aria-label", "Preview " + file.name);
        required("li", row).append(preview);
      }
      fragment.append(row);
    }
    files.replaceChildren(fragment);
    required("#count").textContent = number.format(list.length);
    more.hidden = list.length <= visible;
    required("#tools").hidden = !entries.length;
    message.hidden = list.length !== 0;
    message.textContent = term ? "No matching files" : "No shared files yet";
  }

  search.oninput = sort.onchange = () => {
    visible = pageSize;
    render();
  };
  more.onclick = () => {
    visible += pageSize;
    render();
  };
  dialog.onclose = () => required("#media").replaceChildren();

  return {
    update({ files, mode, archive }: Listing) {
      required<HTMLAnchorElement>("#archive").href = "_app/all.zip?listing=" + archive;
      library.hidden = mode === "receive";
      const snapshot = JSON.stringify(files);
      if (lastList === snapshot) return;
      entries = files;
      render();
      lastList = snapshot;
    },
    expire() {
      if (dialog.open) dialog.close();
      required("#media").replaceChildren();
      required("#archive").removeAttribute("href");
      entries = [];
      files.replaceChildren();
      library.hidden = true;
    },
    showError() {
      lastList = undefined;
      message.hidden = false;
      message.textContent = "Couldn’t update the list. Check your Wi-Fi and refresh.";
    },
  };
}
