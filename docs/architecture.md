# How MyDrop works

MyDrop runs on the computer that owns the shared folder. The computer serves the browser interface and handles transfers. Closing a browser tab leaves the session running on the computer.

```mermaid
flowchart LR
    Browser["Device browser"]
    subgraph Host["Computer running MyDrop"]
        CLI["Local commands"] --> Control["Local session controls"]
        Control --> Server["Python server"]
        Server --> Assets["Browser interface"]
        Server <--> Folder["Shared folder"]
        Server <--> Text["Shared text in memory"]
    end
    Browser <-->|HTTP or HTTPS| Server
```

## Joining a session

The [command-line entry point](../mydrop/cli.py) reads [settings](../mydrop/config.py), starts the [server](../mydrop/server.py) and prints a QR code. Each session has a fresh, random link.

The [request handler](../mydrop/http/handler.py) checks the link and session expiry. With approval enabled, [pairing](../mydrop/http/pairing.py) ties a code to one browser request. A successful attempt sets a session cookie. The server enforces the sharing mode even if a browser requests a hidden action directly.

[Local session controls](../mydrop/session.py) use a separate connection on the computer's loopback address. A private file in the user's state directory holds the control port and token. This lets another terminal stop a session without exposing that command to visiting browsers.

## What happens during an upload

The [browser](../frontend/transfer.ts) sends a file in chunks. Each chunk includes its position and a SHA-256 checksum so the [upload handler](../mydrop/http/uploads.py) can verify it before accepting more data.

```mermaid
sequenceDiagram
    participant B as Browser
    participant S as MyDrop server
    participant F as Shared folder
    loop Each chunk
        B->>S: Send bytes, upload ID, position and checksum
        S->>F: Write to a temporary file
        alt Checksum fails
            S->>F: Remove unverified bytes
            S-->>B: Report checksum mismatch
        else More chunks remain
            S-->>B: Return the next position
        else File complete
            S->>F: Save under an available name
            S-->>B: Return the saved filename
        end
    end
```

If a reply is lost, the same tab can resend the chunk. The server checks the upload ID and position to avoid appending duplicate bytes. It removes idle partial uploads after 30 minutes and keeps receipts for completed uploads until the session ends. Reloading the tab loses the upload ID.

[Storage](../mydrop/storage.py) keeps unfinished files out of the public list. If the destination name is taken, it adds a number to the filename. The same file visibility rules apply to listings, downloads and ZIP archives.

## Downloading a ZIP

The browser sends a fingerprint of the full file listing with the ZIP request. The [download handler](../mydrop/http/downloads.py) compares it with the current listing, copies the files in bounded chunks to a temporary archive and checks the names and sizes before sending a success response. A stale listing requires a refresh. The archive needs space outside the shared folder.

## Keeping browsers in sync

The server watches the shared folder. When a file or the shared text changes, it sends a version number over a live connection. The [browser client](../frontend/app.ts) fetches an updated list when the version changes. If the connection fails, it falls back to periodic checks. A hidden tab reconnects when it becomes visible.

The [shared clipboard](../mydrop/http/clipboard.py) holds one message in memory. Each change updates its revision number. If a browser tries to clear or replace a newer message, MyDrop asks the user to review it first.

See [Development](development.md) for the build, test suites and packaging steps.
