"""Check Git-visible paths and repository-relative Markdown links without a network."""
import posixpath
import re
import subprocess
from pathlib import Path
from urllib.parse import unquote, urlsplit


def paths(*args):
    listing = subprocess.check_output(["git", "ls-files", "-z", *args, "--exclude-standard"])
    return set(listing.decode().split("\0")) - {""}


def broken_links(files):
    for name in sorted(files):
        if not name.endswith(".md"):
            continue
        for link in re.findall(r"\]\(([^()\s]+)\)", Path(name).read_text()):
            url = urlsplit(link)
            if url.scheme in {"http", "https", "mailto"} or not url.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path)))
            if target not in files and not any(path.startswith(target + "/") for path in files):
                yield f"{name} links to unavailable {link}"


def check():
    errors = [f"Tracked despite ignore rules: {p}" for p in sorted(paths("--cached", "--ignored"))]
    visible = paths("--cached", "--others")
    for name in sorted(visible):
        if not Path(name).is_file() or Path(name).is_symlink():
            errors.append(f"Missing or symlinked file: {name}")
        if name.startswith("reports/") and name not in {
            "reports/capability.md", "reports/contracts.md", "reports/rl.md", "reports/v2.md",
            "reports/families.csv", "reports/sensitivity.csv", "reports/capability.svg", "reports/sensitivity.svg",
        }:
            errors.append(f"Unreviewed report path: {name}")
    errors.extend(broken_links(visible))
    if errors:
        raise SystemExit("\n".join(errors))
    print(f"Checked {len(visible)} Git-visible files and local Markdown paths.")


if __name__ == "__main__":
    check()
