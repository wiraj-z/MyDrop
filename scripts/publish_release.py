"""Create a GitHub release or attach missing files without replacing published assets."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def publish(repo, tag, commit, notes, files):
    # A retry must still refer to the same commit that produced the packages.
    ref = f"repos/{repo}/commits/refs/tags/{tag}"
    current = subprocess.check_output(["gh", "api", ref, "--jq", ".sha"], text=True).strip()
    if current != commit:
        raise ValueError(f"{tag} no longer points to the tested commit {commit}")

    # List releases so a failed lookup never looks like a missing release.
    pages = json.loads(
        subprocess.check_output(
            ["gh", "api", f"repos/{repo}/releases?per_page=100", "--paginate", "--slurp"]
        )
    )
    release = next((r for page in pages for r in page if r["tag_name"] == tag), None)
    command = ["gh", "release", "--repo", repo]
    if release is None:
        subprocess.run(
            [*command, "create", tag, "--verify-tag", "--notes-file", notes, *files], check=True
        )
        return

    # Check every existing file before uploading anything, including checksums.txt.
    assets = {asset["name"]: asset for asset in release["assets"]}
    missing = []
    for path in files:
        asset = assets.get(path.name)
        if asset is None:
            missing.append(path)
            continue
        with path.open("rb") as stream:
            digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
        if asset["state"] != "uploaded" or asset.get("digest") != digest:
            raise ValueError(f"Cannot verify {path.name} on {tag}. No files were uploaded.")

    if missing:
        subprocess.run([*command, "upload", tag, *missing], check=True)
    else:
        print(f"All files on {tag} already match this build.")


if __name__ == "__main__":
    publish(
        os.environ["GITHUB_REPOSITORY"],
        os.environ["GITHUB_REF_NAME"],
        os.environ["GITHUB_SHA"],
        sys.argv[1],
        [Path(name) for name in sys.argv[2:]],
    )
