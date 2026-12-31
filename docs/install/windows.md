# Install MyDrop on Windows

[All systems](../getting-started.md) · [Run without installing](#run-without-installing) · [Update or uninstall](../getting-started.md#update-or-remove-mydrop)

Open **Settings → System → About** and look for **System type**. Use this download if it says **64-bit operating system, x64-based processor**. For an ARM processor, try [installing from source](../getting-started.md#from-source).

## 1. Download and extract MyDrop

1. [Download MyDrop-Windows.zip](https://github.com/wiraj-z/MyDrop/releases/latest/download/MyDrop-Windows.zip). You can [check the download](../getting-started.md#verify-a-download) before opening it.
2. In **File Explorer**, open **Downloads**. Right-click the ZIP, choose **Extract All…**, then click **Extract**.
3. Open the extracted folder. Keep `MyDrop.exe`, `install.ps1` and `MyDrop-NOTICES.txt` together. Windows may hide the file extensions.

## 2. Open PowerShell and install

Click the **address bar** at the top of the extracted folder, type `powershell` and press **Enter**. This opens PowerShell in that folder. Paste the command below and press **Enter**.

```powershell
.\install.ps1
```

Look for **Installed** followed by the location of `mydrop.exe`. The installer adds MyDrop to your user account.

<details>
<summary>PowerShell says scripts are disabled or the script isn't signed</summary>

You can [run MyDrop directly](#run-without-installing) or install it by hand without changing PowerShell's security settings.

1. In File Explorer, enter `%LOCALAPPDATA%\Programs` in the address bar. If **Programs** is missing, open `%LOCALAPPDATA%` and create it there.
2. Inside **Programs**, create a folder called `MyDrop`. Copy `MyDrop.exe` and `MyDrop-NOTICES.txt` from the extracted folder into it. If they're already there, see [how to update](../getting-started.md#zip-installations).
3. Click the address bar in the new **MyDrop** folder and copy the full path.
4. Search **Start** for **Edit environment variables for your account**. Under **User variables**, select **Path → Edit → New**, paste the folder path and click **OK** in each window.
5. Continue with step 3 below.

</details>

## 3. Start sharing

Close PowerShell. Open **Start**, type `PowerShell` and open it again. Run these commands one at a time.

```powershell
mydrop --version
mydrop --approve
```

The first command prints the version. The second shows a QR code. If Windows Firewall asks about MyDrop, allow it only on a trusted **Private** network. Leave PowerShell open and [connect your phone](../../README.md#connect-your-phone).

If PowerShell says `mydrop` is **not recognized** after installation, you can start it by its full path.

```powershell
& "$env:LOCALAPPDATA\Programs\MyDrop\mydrop.exe" --approve
```

## Run without installing

After step 1, open PowerShell in the extracted folder as shown in step 2. Run this command instead of the installer.

```powershell
.\MyDrop.exe --approve
```

[Connect your phone](../../README.md#connect-your-phone). Keep the extracted folder and use the same command there next time.

---

**Where are my files?** Paste `%USERPROFILE%\MyDrop\shared` into the File Explorer address bar and press **Enter**. If you changed the folder, use the path shown in PowerShell.
