# Using MyDrop

[First transfer](../README.md#quick-start) · [Settings](configuration.md) · [Troubleshooting](troubleshooting.md)

The computer runs the session. Other devices join by opening the link in a browser. Between examples, stop a foreground session with **Ctrl+C** or a background session with `mydrop stop`.

## Choose what visitors can do

The mode names describe what the **computer** does. These examples ask for a one-time code when a browser joins.

**Send files to visitors** — They can browse and download files.

```sh
mydrop --approve --mode send
```

**Collect files from visitors** — They can upload without seeing the contents of your folder.

```sh
mydrop --approve --mode receive
```

**Share both ways** — Everyone who joins can upload, download and share text with the default clipboard settings.

```sh
mydrop --approve --mode both
```

Running MyDrop without options uses your [saved settings](configuration.md). With a fresh installation it shares both ways and anyone with the link can join.

```sh
mydrop
```

## Share another folder

Run this from the directory that contains `Photos`. MyDrop creates the folder if it's missing. Check the path printed in the terminal before sharing the link.

```sh
mydrop --approve --folder "./Photos"
```

By default, visitors see only files directly inside the shared folder. To include existing subfolders and allow **Choose folder** in browsers that support it, start with this command.

```sh
mydrop --approve --folder "./Photos" --folders
```

Use a dedicated folder under your control. Avoid folders modified by other users, sync tools or mount changes during sharing. MyDrop skips dotfiles, symbolic links, Windows junctions and files with the Windows hidden attribute. Review the rest of the folder before giving anyone access.

## Send and find files

- **Upload** with **Choose files** or drag files onto the page. If `photo.jpg` already exists, MyDrop keeps it and saves the new copy as `photo (1).jpg` if that name is free.
- **Retry** an interrupted upload from the same tab while the session is still active. The receiver clears idle partial uploads after 30 minutes, even with session expiry disabled. Cleanup normally runs within another 30 seconds. Closing or reloading the tab loses the retry button. A new selection starts a new upload.
- **Find a file** by typing part of its name or path into **Search files**. Sort by **Newest**, **Name** or **Largest**. Choose **Refresh shared files** if the list looks out of date.
- **Preview** JPEG, PNG, WebP, GIF, MP4 or WebM files when your browser can display them. Tap the filename to download the file.
- **Download all (ZIP)** includes every visible file in the share, even when a search has narrowed the list. MyDrop prepares one ZIP per session at a time in system temporary storage outside the share. Allow room for the complete archive. If files change or become unreadable, check the error in the new tab, refresh the list and retry. Keep originals until you verify the download.

When the progress bar fills, the browser may still show **Waiting for save confirmation…**. Look for the saved filename under **Completed uploads**. If you see **Save unconfirmed**, choose **Retry** in the same tab to check with the same upload ID.

**Cancel** and **Dismiss** request cleanup of unfinished data. A save already underway may finish. Neither action deletes a saved file. Check the receiver before starting over.

The server keeps up to 65,536 browser upload records per session, including receipts for saved files. A full registry refuses new IDs. Let active work finish and start a fresh session. Use storage supporting hard links or atomic rename without replacement. If neither works, move the share to a supported local filesystem.

## Send a link or note

In a two-way session, open the link on both devices. To open it on the computer, use a second terminal.

```sh
mydrop open
```

1. Under **Shared clipboard**, paste your text and choose **Send text**.
2. On the other device, choose **Copy**. If your browser selects the text instead, use the device's own copy command.
3. Choose **Clear for everyone** when you're done. This clears the shared text. Copies already saved on other devices stay there.

Everyone in the session can read and replace the latest message. The default limit is 64 KiB of UTF-8 text. If someone else changes the text first, review their message and try again.

## Keep sharing in the background

Start a background session to keep it running after closing the terminal. Tray controls require a foreground session, so this command turns them off for this launch.

```sh
mydrop start --background --no-tray --approve
```

Check pending requests and match the request ID on the phone to its code. Only browsers receiving live updates appear in the list of live browsers.

```sh
mydrop devices
```

Show the QR code and session link again.

```sh
mydrop qr
```

List running, stopping and expired sessions.

```sh
mydrop status
```

Stop sharing when you're done. MyDrop lets accepted requests finish. If stopping takes more than five seconds, check `mydrop status` and wait for the session to disappear before moving files or restarting.

```sh
mydrop stop
```

The link expires after 30 minutes of inactivity by default. The browser disables new transfers once it receives an expiry response. Stop an expired session and start a new one for a fresh link. See [session state](configuration.md#session-state) for managing multiple sessions.

## Use the desktop tray

On a desktop with tray support, start a foreground session with the tray menu. [Source installations](getting-started.md#from-source) need the desktop extra.

```sh
mydrop --tray --approve
```

Use the menu to open MyDrop, open the shared folder, see live browsers or stop sharing. Upload notifications depend on desktop support.
