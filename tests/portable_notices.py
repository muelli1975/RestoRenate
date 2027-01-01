"""Reproduce portable runtime notices and compare PyInstaller file lists."""
import difflib
import gzip
import hashlib
import json
from pathlib import Path
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from package_notices import render


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verify_notice(section):
    index = {x["path"].removeprefix("RestoRenate/"): x for x in section["files"]}
    text = render(index)
    name = "licenses/THIRD_PARTY_NOTICES.md"
    assert digest(text.encode("utf-8")) == index[name]["sha256"], name
    return text


def check_exiftool(report):
    """The author tarball and source tag may include different documentation."""
    root = "RestoRenate/tools/exiftool/"
    def files(side):
        return {item["path"][len(root):]: item["sha256"] for item in report[side]["files"]
                if item["path"].startswith(root)}
    previous, current = files("previous"), files("candidate")
    def runtime(index):
        return {name: sha for name, sha in index.items()
                if name == "exiftool" or name.startswith("lib/")}
    before, after = runtime(previous), runtime(current)
    assert "exiftool" in before and "lib/Image/ExifTool.pm" in before
    changed = sorted(k for k in previous.keys() & current.keys() if previous[k] != current[k])
    print("EXIFTOOL", report["spec"]["platform"], len(before), len(after),
          "added", sorted(current.keys() - previous.keys()), "missing", sorted(previous.keys() - current.keys()),
          "changed", changed)
    assert before == after, "Bundled ExifTool code differs from the verified predecessor"


def native(inventory):
    with gzip.open(inventory) as stream:
        report = json.load(stream)
    check_exiftool(report)
    old, new = [verify_notice(report[key]) for key in ("previous", "candidate")]
    diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(), n=0))
    print("NOTICES", report["spec"]["platform"], diff)
    assert old.count("coloredlogs 15.0.1") == 1
    assert old.replace("coloredlogs 15.0.1", "coloredlogs 15.0.2").replace(
        "coloredlogs-15.0.1.dist-info", "coloredlogs-15.0.2.dist-info") == new


def windows(inventory, directory):
    with gzip.open(inventory) as stream:
        report = json.load(stream)
    lists = []
    for key in ("previous", "candidate"):
        section = report[key]
        archive, = section["archives"]
        path, = Path(directory).rglob(archive["name"])
        with path.open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == archive["sha256"]
        item, = (x for x in section["files"] if x["path"] == "RestoRenate/licenses/pyinstaller-files.json")
        with zipfile.ZipFile(path) as z:
            raw = z.read(item["path"])
            assert digest(raw) == item["sha256"]
        doc = json.loads(raw)
        print("FILES", key, type(doc).__name__, len(doc))
        lists.append(json.dumps(doc, sort_keys=True, indent=2).splitlines())
    diff = list(difflib.unified_diff(*lists, n=0))
    print("FILE LIST CHANGES", len(diff), json.dumps(diff[:24])[:2400])
    if not diff:
        print("Same normalized JSON content")


if __name__ == "__main__":
    assert __debug__
    if len(sys.argv) == 2:
        native(sys.argv[1])
    else:
        windows(*sys.argv[1:])
