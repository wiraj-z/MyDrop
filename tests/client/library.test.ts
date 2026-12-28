import { expect, test, vi } from "vitest";
import { element, fetchList, listing, sample, settle } from "./support";

test("renders text safely, encodes download names and preserves unchanged links", async () => {
  expect(element("#message").textContent).toContain("No shared files");
  fetchList.mockImplementation(async () => listing([sample]));
  element("#refresh").click();
  await settle();
  const link = element("#files a");
  expect(link.getAttribute("href")).toBe(encodeURIComponent(sample.name));
  expect(link.querySelector("img")).toBeNull();
  expect(element("#files b").textContent).toBe(sample.name);
  expect(element("#files small").textContent).toContain("MB");
  expect(element("#count").textContent).toBe("1");
  expect(element("#message").hidden).toBe(true);
  element("#refresh").click();
  await settle();
  expect(element("#files a")).toBe(link);
});

test("searches, sorts, pages and previews media without fetching everything", async () => {
  const files = Array.from({ length: 52 }, (_, i) => ({
    name: "photo" + i,
    size: i,
    modified: i,
    preview: i === 51 ? "video/mp4" : "image/png",
  }));
  fetchList.mockResolvedValueOnce(
    Response.json({ files, refresh: 0, mode: "send", archive: "all" }),
  );
  element("#refresh").click();
  await settle();
  expect(document.querySelectorAll("#files li")).toHaveLength(50);
  element("#more").click();
  expect(document.querySelectorAll("#files li")).toHaveLength(52);
  const sort = element<HTMLSelectElement>("#sort");
  sort.value = "name";
  sort.dispatchEvent(new Event("change"));
  expect(element("#files b").textContent).toBe("photo0");
  const dialog = element<HTMLDialogElement>("#preview");
  dialog.showModal = vi.fn();
  element("#files button").click();
  expect(element("#media img").getAttribute("src")).toBe("photo0?preview");
  sort.value = "size";
  sort.dispatchEvent(new Event("change"));
  element("#files button").click();
  expect(element<HTMLVideoElement>("video").controls).toBe(true);
  dialog.dispatchEvent(new Event("close"));
  expect(element("#media").children.length).toBe(0);
  const search = element<HTMLInputElement>("#search");
  search.value = "none";
  search.dispatchEvent(new Event("input"));
  expect(element("#message").textContent).toBe("No matching files");
  expect(element("#archive").getAttribute("href")).toBe("_app/all.zip?listing=all");
  expect(element("#archive").hasAttribute("download")).toBe(false);
  vi.stubGlobal("matchMedia", () => ({ matches: false }));
  element("#theme").click();
  expect(document.documentElement.style.colorScheme).toBe("dark");
  element("#theme").click();
  expect(document.documentElement.style.colorScheme).toBe("light");
});
