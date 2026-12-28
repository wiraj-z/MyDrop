import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once } from "node:events";
import { createInterface } from "node:readline";

test("mobile-friendly sharing, interruption recovery and accessible controls", async ({ page }) => {
  const folder = await mkdtemp(join(tmpdir(), "mydrop-"));
  const python = process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python";
  const server = spawn(
    python,
    [
      "-u",
      "mydrop.py",
      "--host",
      "127.0.0.1",
      "--folder",
      folder,
      "--chunk-bytes",
      "4",
      "--refresh",
      "1",
    ],
    { stdio: ["ignore", "pipe", "inherit"] },
  );
  try {
    let url = "";
    for await (const line of createInterface({ input: server.stdout })) {
      if (line.includes("http://")) {
        url = line.slice(line.indexOf("http://"));
        break;
      }
    }
    await page.goto(url);
    await expect(page.locator("#connection")).toHaveText("Connected");
    const other = await page.context().newPage();
    await other.goto(url);
    await expect(other.locator("#connection")).toHaveText("Connected");
    const text = "Meet at 5 📎\n<plain text>";
    await page.getByLabel("Text to share").fill(text);
    await page.getByRole("button", { name: "Send text" }).click();
    await expect(other.getByLabel("Shared text", { exact: true })).toHaveValue(text);
    await other.getByRole("button", { name: "Copy", exact: true }).click();
    await expect(other.locator("#clipStatus")).toHaveText(/Copied|Text selected/);
    await other.getByRole("button", { name: "Clear for everyone" }).click();
    await expect(page.locator("#clipReceived")).toBeHidden();
    await other.close();
    const content = Buffer.from("a multi-part file");
    let interrupt = true;
    await page.route("**/sample.txt", async (route) => {
      if (
        route.request().method() === "PUT" &&
        interrupt &&
        route.request().headers()["upload-offset"] === "4"
      ) {
        interrupt = false;
        // WebKit interception can omit the Blob body. Forward the known fixture bytes
        // with the original upload ID, offset and checksum, then lose only the reply.
        expect((await route.fetch({ postData: content.subarray(4, 8) })).status()).toBe(204);
        await route.abort();
      } else await route.continue();
    });
    await page
      .locator("#picker")
      .setInputFiles({ name: "sample.txt", mimeType: "text/plain", buffer: content });
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.locator("#history")).toContainText("sample.txt");
    expect(await readFile(join(folder, "sample.txt"))).toEqual(content);
    expect((await readdir(folder)).filter((name) => !name.endsWith(".lock"))).toEqual([
      "sample.txt",
    ]);
    const response = await page.request.get(url + "sample.txt", {
      headers: { Range: "bytes=2-5" },
    });
    expect(response.status()).toBe(206);
    expect(await response.body()).toEqual(content.subarray(2, 6));
    await writeFile(join(folder, "other.jpg"), "external");
    await expect(page.locator("#files a")).toHaveCount(2);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
    ).toBeTruthy();
    const archiveLink = await page.locator("#archive").getAttribute("href");
    expect(archiveLink).toMatch(/^_app\/all\.zip\?listing=[a-f0-9]{64}$/);
    await writeFile(join(folder, "other.jpg"), "changed contents");
    const stale = await page.context().newPage();
    expect((await stale.goto(url + archiveLink))?.status()).toBe(409);
    await expect(stale.locator("body")).toContainText("Refresh the list");
    await stale.close();
    let loseFinal = true;
    await page.route("**/lost.txt", async (route) => {
      if (loseFinal && route.request().headers()["upload-offset"] === "4") {
        loseFinal = false;
        expect((await route.fetch({ postData: Buffer.from("done") })).status()).toBe(201);
        await route.abort();
      } else await route.continue();
    });
    await page
      .locator("#picker")
      .setInputFiles({ name: "lost.txt", mimeType: "text/plain", buffer: Buffer.from("all done") });
    await expect(page.locator("#queue")).toContainText("Save unconfirmed");
    await expect(page.locator("#history")).not.toContainText("lost.txt");
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.locator("#history li").filter({ hasText: "lost.txt" })).toHaveCount(1);
    expect((await readdir(folder)).filter((name) => name.startsWith("lost"))).toEqual(["lost.txt"]);
    expect(await readFile(join(folder, "lost.txt"), "utf8")).toBe("all done");
    const result = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    await page.getByRole("button", { name: "Preview other.jpg" }).click();
    await expect(page.locator("#preview")).toBeVisible();
    await page.route("**/_app/files", (route) => route.fulfill({ status: 410 }));
    await page.evaluate(() => window.dispatchEvent(new Event("online")));
    await expect(page.locator("#expired")).toBeVisible();
    await expect(page.locator("#preview")).toBeHidden();
    await expect(page.locator("#drop")).toBeHidden();
    await expect(page.locator("#library")).toBeHidden();
    expect(result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)])).toEqual([]);
  } finally {
    if (server.exitCode === null) {
      const exit = once(server, "exit");
      server.kill();
      await exit;
    }
    await rm(folder, { recursive: true, force: true });
  }
});
