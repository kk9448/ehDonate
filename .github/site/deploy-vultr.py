"""Install the public website-build branch on Vultr. Run periodically as root."""
import fcntl
import sys
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tarfile
import tempfile

ROOT = Path("/www/wwwroot/ehdonate-release.GazjdflU")
STATE = Path("/var/lib/ehdonate-sync")
MANIFEST_URL = "https://raw.githubusercontent.com/kk9448/ehDonate/{commit}/site/build.json"
ARCHIVE_URL = "https://codeload.github.com/kk9448/ehDonate/tar.gz/{commit}"
SITE_URL = "https://sinner.ehentai.info/"
REVISION = re.compile(r"^[a-f0-9]{40}$")
DIGEST = re.compile(r"^[a-f0-9]{64}$")


def download(url, destination):
    subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                    "--connect-timeout", "15", "--max-time", "180",
                    "--retry", "2", "--output", str(destination), url], check=True)


def sha256(path):
    with path.open("rb") as file:
        digest = hashlib.sha256()
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
        return digest.hexdigest()


def managed_path(value):
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or any(part.startswith(".") for part in path.parts):
        raise ValueError("Invalid managed path: " + value)
    if path.parts[0] == "repo-media":
        return path
    if len(path.parts) == 1 and (path.suffix == ".html" and path.name != "course.html" or path.name == "favicon.png"):
        return path
    raise ValueError("Unexpected managed path: " + value)


def load_manifest(path):
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not REVISION.fullmatch(manifest["revision"]) or "index.html" not in manifest["files"] or "favicon.png" not in manifest["files"]:
        raise ValueError("Malformed build manifest")
    for name, digest in manifest["files"].items():
        managed_path(name)
        if not DIGEST.fullmatch(digest):
            raise ValueError("Malformed checksum for " + name)
    return manifest


def extract_site(archive, destination, manifest):
    seen = set()
    with tarfile.open(str(archive), "r:gz") as tar:
        for member in tar:
            parts = PurePosixPath(member.name).parts
            if len(parts) < 3 or parts[1] != "site" or member.isdir():
                continue
            name = str(PurePosixPath(*parts[2:]))
            if name == "build.json":
                continue
            if not member.isfile() or name not in manifest["files"] or name in seen:
                raise ValueError("Unexpected archive entry: " + name)
            target = destination / managed_path(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as source, target.open("wb") as output:
                shutil.copyfileobj(source, output)
            target.chmod(0o644)
            if sha256(target) != manifest["files"][name]:
                raise ValueError("Checksum mismatch: " + name)
            seen.add(name)
    if seen != set(manifest["files"]):
        raise ValueError("Incomplete or superseded GitHub build")


def remove_previous_generated_files(stage):
    old_manifest = stage / "build.json"
    if old_manifest.exists():
        for name in load_manifest(old_manifest)["files"]:
            path = stage / managed_path(name)
            if path.is_file():
                path.unlink()
    else:
        for page in stage.glob("*.html"):
            if page.name != "course.html" and '<meta name="source-revision"' in page.read_text(encoding="utf-8"):
                page.unlink()
        if (stage / "repo-media").is_dir():
            shutil.rmtree(str(stage / "repo-media"))
    if old_manifest.exists():
        old_manifest.unlink()


def published_commit():
    # Resolve the branch independently. The notification cannot supply a URL or choose a revision.
    data = subprocess.check_output([
        "git", "ls-remote", "--exit-code", "https://github.com/kk9448/ehDonate.git",
        "refs/heads/website-build"], timeout=30)
    sha, ref = data.decode("ascii").strip().split()
    if not REVISION.fullmatch(sha) or ref != "refs/heads/website-build":
        raise ValueError("Invalid published revision")
    return sha


def deploy():
    if not (ROOT / "index.html").is_file() or not (ROOT / "course.html").is_file():
        raise RuntimeError("Expected existing static website not found")
    with tempfile.TemporaryDirectory(prefix="ehdonate-sync-", dir=str(ROOT.parent)) as working:
        work = Path(working)
        manifest_path = work / "build.json"
        commit = published_commit()
        download(MANIFEST_URL.format(commit=commit), manifest_path)
        manifest = load_manifest(manifest_path)
        current = ROOT / "build.json"
        if current.exists() and load_manifest(current)["revision"] == manifest["revision"]:
            print("Active " + manifest["revision"])
            return
        archive = work / "site.tar.gz"
        download(ARCHIVE_URL.format(commit=commit), archive)
        stage = work / "stage"
        shutil.copytree(str(ROOT), str(stage), symlinks=True)
        remove_previous_generated_files(stage)
        extract_site(archive, stage, manifest)
        shutil.copyfile(str(manifest_path), str(stage / "build.json"))

        if published_commit() != commit:
            raise RuntimeError("Build superseded during download")
        previous = work / "previous"
        os.rename(str(ROOT), str(previous))
        try:
            os.rename(str(stage), str(ROOT))
            response = subprocess.check_output([
                "curl", "--fail", "--silent", "--show-error", "--max-time", "15",
                "--noproxy", "*", "--resolve", "sinner.ehentai.info:443:127.0.0.1", SITE_URL])
            if hashlib.sha256(response).hexdigest() != manifest["files"]["index.html"]:
                raise RuntimeError("Deployed homepage verification failed")
        except BaseException:
            if ROOT.exists():
                os.rename(str(ROOT), str(stage))
            os.rename(str(previous), str(ROOT))
            raise
        # Retain one automated previous release, independently of manual backups.
        backup = ROOT.parent / (ROOT.name + ".auto-previous")
        if backup.exists():
            shutil.rmtree(str(backup))
        os.rename(str(previous), str(backup))
        print("Deployed " + manifest["revision"], flush=True)


if __name__ == "__main__":
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / "deploy.lock").open("a") as lock:
        flags = fcntl.LOCK_EX
        if sys.argv[1:] != ["--notify"]:
            flags |= fcntl.LOCK_NB
        try:
            fcntl.flock(lock, flags)
        except BlockingIOError:
            raise SystemExit(0)
        deploy()
