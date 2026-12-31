# Install MyDrop on Linux

[All systems](../getting-started.md) · [Check a download](../getting-started.md#verify-a-download) · [Update or uninstall](../getting-started.md#update-or-remove-mydrop)

Open **Terminal**, type `uname -m` and press **Enter**. If you see `x86_64`, choose **one** method below. For `aarch64` or another result, try [installing from source](../getting-started.md#from-source).

## Ubuntu, Debian or Fedora

Download the package for your system. For other distributions or to install without an administrator password, [use the ZIP](#standalone-linux).

| Tested on | Download | Install command |
| --- | --- | --- |
| Ubuntu 24.04 or Debian 13 | [mydrop.deb](https://github.com/wiraj-z/MyDrop/releases/latest/download/mydrop.deb) | `sudo apt install ./mydrop.deb` |
| Fedora 44 | [mydrop.rpm](https://github.com/wiraj-z/MyDrop/releases/latest/download/mydrop.rpm) | `sudo dnf install ./mydrop.rpm` |

1. Open the folder where you saved the file, usually **Downloads**. Right-click an empty space and choose **Open in Terminal** or **Open in Console**. You can also type `cd ~/Downloads` in Terminal and press **Enter** if you saved it there.
2. Copy the **install command** from your row above. In Terminal, right-click, choose **Paste** and press **Enter**. Keep the `./` so the command uses your downloaded file.
3. Type your password if asked and press **Enter**. It's normal for the password to stay invisible. Confirm the installation when prompted.
4. When the command finishes, [start sharing](#start-sharing).

## Standalone Linux

This installs MyDrop just for your account. You don't need `sudo`.

1. [Download MyDrop-Linux.zip](https://github.com/wiraj-z/MyDrop/releases/latest/download/MyDrop-Linux.zip).
2. In your file manager, right-click the ZIP and extract it into its own folder. Keep `MyDrop`, `install.sh` and `MyDrop-NOTICES.txt` together.
3. Open that folder, right-click an empty space and choose **Open in Terminal**. Run the installer.

```sh
sh install.sh
```

Look for **Installed** followed by a path ending in `/mydrop`. [Start sharing](#start-sharing) once you see this message.

<details>
<summary>Run the ZIP without installing</summary>

Open a terminal in the extracted folder and run these commands instead of the installer.

```sh
chmod +x MyDrop
./MyDrop --approve
```

[Connect your phone](../../README.md#connect-your-phone). Next time, run `./MyDrop --approve` from that same folder.

</details>

## Start sharing

Run these commands one at a time as your regular user, without `sudo`. The first prints the version. The second shows a QR code.

```sh
mydrop --version
mydrop --approve
```

Leave the terminal open and [connect your phone](../../README.md#connect-your-phone).

- **Add … to your PATH** or **command not found** after a ZIP install? Run `"$HOME/.local/bin/mydrop" --approve` to start now, or [set up the shorter command](../troubleshooting.md#the-terminal-cant-find-mydrop).
- **Missing GLIBC version?** The packages and ZIP use the same program. Try [installing from source](../getting-started.md#from-source) if your system has an older version of this library.

---

**Where are my files?** Open your home folder, then **MyDrop → shared**. If you changed the folder, use the path shown in the terminal.
