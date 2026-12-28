# Contributing to MyDrop

A clear bug report, a better explanation or a small fix can all help. Please follow the [community guidelines](CODE_OF_CONDUCT.md).

## Report a problem or suggest an idea

Search [existing issues](https://github.com/wiraj-z/MyDrop/issues) first. If you don't see a match, [open an issue](https://github.com/wiraj-z/MyDrop/issues/new/choose). For a bug, tell us what you tried, what happened and what you expected. For an idea, describe the task you're trying to complete.

Keep session links, QR codes, pairing codes, private paths and personal files out of public reports. [Report vulnerabilities privately](SECURITY.md).

## Make a change

1. Fork the repository and create a branch from `main` in your fork. For a large change, consider discussing the idea in an issue first.
2. For code changes, follow the [development setup](docs/development.md#set-up-a-checkout). For a documentation fix, you can edit the Markdown directly on GitHub.
3. Keep the change focused. Follow the surrounding code and use Ruff for Python and Prettier for the browser client. Edit TypeScript in `frontend/` and [rebuild the browser bundle](docs/development.md#where-to-make-changes) before committing.
4. Add a test for changed behavior where practical. Use temporary folders and sample files for transfer tests. Update any instructions affected by the change.

## Check your work

For code changes, run the standard checks from the repository root.

```sh
npm run lint
npm test
```

For changes to browser interactions, also run the [browser tests](docs/development.md#browser-tests) if your environment supports them. For documentation changes, preview the rendered page, follow its links and check any commands you changed.

## Open a pull request

Push your branch to your fork and open a pull request against `main`. Explain the problem, summarize the change and list what you tested. Mention anything you couldn't check. Link a related issue if there is one.

For a visual change, a screenshot with sample files can help reviewers. Crop out the address bar, terminal and any private details.
