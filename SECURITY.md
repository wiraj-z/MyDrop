# Reporting a security issue

Please [report a vulnerability privately on GitHub](https://github.com/wiraj-z/MyDrop/security/advisories/new). Keep details out of public issues and pull requests while the problem is under review.

Examples include someone bypassing browser approval, accessing files outside the shared folder or controlling another user's session.

## What to include

- Your MyDrop version, installation method, operating system and browser.
- The sharing mode and whether you used browser approval or HTTPS.
- Steps to reproduce the issue with sample files on devices you control.
- What happened, what you expected and who could be affected.

Remove real session links, QR codes, pairing codes, cookies, private keys, local session records and personal files from your report. Keep follow-up details in the private report.

## Sharing safely

Use a dedicated folder on a trusted network. By default, anyone with the session link can upload and download files and read or replace shared text. If a link leaks, stop the session and start a new one.

[Browser approval and sharing modes](docs/usage.md#choose-what-visitors-can-do) limit access. To encrypt traffic, [configure HTTPS](docs/configuration.md#https). Keep certificates and private keys outside the shared folder.
