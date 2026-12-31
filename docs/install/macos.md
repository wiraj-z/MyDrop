# Install MyDrop on macOS

[All systems](../getting-started.md) · [Run without installing](#run-without-installing) · [Update or uninstall](../getting-started.md#update-or-remove-mydrop)

Open the **Apple menu → About This Mac**. If **Chip** shows an Apple M-series chip, use this download. If **Processor** shows Intel, [install from source](../getting-started.md#from-source).

## 1. Download and open the folder

1. [Download MyDrop-macOS.zip](https://github.com/wiraj-z/MyDrop/releases/latest/download/MyDrop-macOS.zip). You can [check the download](../getting-started.md#verify-a-download) before opening it.
2. In **Finder → Downloads**, double-click the ZIP if your browser hasn't already opened it. Find the folder containing `MyDrop`, `install.sh` and `MyDrop-NOTICES.txt`. Keep them together.
3. Press **Command + Space**, type `Terminal` and press **Return**.
4. Type `cd` followed by a space. Drag the **extracted folder** from Finder into Terminal and press **Return**. This fills in the folder's location for you.

## 2. Install MyDrop

Paste this command into Terminal and press **Return**.

```sh
sh install.sh
```

Look for **Installed** followed by a path ending in `/mydrop`. By default, the installer puts MyDrop in `~/.local/bin`.

If the installer says **Add … to your PATH**, Terminal needs to know where to find MyDrop. For the standard Mac shell (zsh) and the default folder, run this once, then open a new Terminal window with **Command + N**.

```sh
printf '\nexport PATH="$HOME/.local/bin:$PATH"\n' >> "$HOME/.zshrc"
```

## 3. Start sharing

Run these commands one at a time. The first prints the version. The second shows a QR code.

```sh
mydrop --version
mydrop --approve
```

If your Mac asks for local network access when you start MyDrop, allow it on your trusted network. Leave Terminal open and [connect your phone](../../README.md#connect-your-phone).

- **Command not found?** Run `"$HOME/.local/bin/mydrop" --approve` to use the default installation directly.
- **macOS can't verify the developer?** [Check the download](../getting-started.md#verify-a-download) and review [Apple's instructions for opening downloaded apps](https://support.apple.com/en-us/102445). Only proceed if you trust the file. Stop if macOS reports malware or damage.

## Run without installing

After step 1, run these commands in the extracted folder. The first gives you permission to run the file.

```sh
chmod +x MyDrop
./MyDrop --approve
```

[Connect your phone](../../README.md#connect-your-phone). Next time, open Terminal in the same folder and run `./MyDrop --approve`.

---

**Where are my files?** In Finder press **Command + Shift + G**, enter `~/MyDrop/shared` and press **Return**. If you changed the folder, use the path shown in Terminal.
