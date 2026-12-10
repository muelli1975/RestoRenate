"""Replace only the tested Windows asset and its checksum; preserve release prose."""
import hashlib
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from release_assets import api, gh, replace_assets


def sha(data):
    return hashlib.sha256(data).hexdigest()


def update(folder):
    record = json.loads((folder / "refresh.json").read_bytes())
    tag, name = record["tag"], record["name"]
    repo = "repos/" + os.environ["GITHUB_REPOSITORY"]
    release = json.loads(api(repo + "/releases/tags/" + tag))
    assets = {a["name"]: a for a in release["assets"]}
    package = folder / name
    old, new = record["before"], record["after"]
    if sha(package.read_bytes()) != new or assets[name]["digest"] != "sha256:" + old:
        raise ValueError(f"Release changed or artifact checksum mismatch for {tag}")
    body = release["body"]
    if body.count(old) != 1:
        raise ValueError(f"Unexpected download table for {tag}")
    with TemporaryDirectory() as tmp:
        stage = Path(tmp)
        manifest = "SHA256SUMS.txt"
        gh("release", "download", tag, "-p", manifest, "-D", stage)
        previous = (stage / manifest).read_bytes()
        if sha(previous) != assets[manifest]["digest"].removeprefix("sha256:") or previous.count(old.encode()) != 1:
            raise ValueError(f"Unexpected checksum file for {tag}")
        (stage / manifest).write_bytes(previous.replace(old.encode(), new.encode()))
        files = {name: package, manifest: stage / manifest}
        replace_assets(release, files, body.replace(old, new), stage)
        print(f"{tag}: verified public Windows download {new}", flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    for version in ("1.3", "1.2", "1.1", "1.0"):
        if not (root / f"windows-{version}/refresh.json").is_file():
            raise ValueError(f"Missing tested artifact for {version}")
    for version in ("1.3", "1.2", "1.1", "1.0"):
        update(root / f"windows-{version}")
