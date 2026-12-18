#!/usr/bin/env python3
"""Pulls the learning modules' data from the server into a new dated folder (stage "raw" in design_notes.md).

    python pull.py                    pull everything
    python pull.py --config FILE      with another config, e.g. for the local portal

The first run makes the config (~/.config/interapt/config.toml) with a new personal key and prints the line that has
to go into api/config.php on the server.

Each pull is a folder interapt-data/raw/database/<time in UTC>/ with one file per table (<table>.jsonl, one row per line, as
the database has it) and manifest.json. helpers/load.py reads it into pandas. interapt-data/ is in .gitignore and must stay
there: it holds the students' data, which is never shared. Only the standard library is needed.
"""

import argparse
import getpass
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "interapt-data"
DEFAULT_CONFIG = Path.home() / ".config" / "interapt" / "config.toml"

CONFIG_TEMPLATE = """\
# Config of interapt-analysis/pull.py. Holds a personal key: don't share this file.

# The pulls go to interapt-data/ beside pull.py. Another place, e.g. for the local portal's data:
# data_dir = "~/interapt-data-local"

[portal]
url = "https://interapt.uni-goettingen.de"
key = "{key}"
"""


class PullError(Exception):
    """Something the user can act on: shown as one line, without a traceback."""


def create_config(path: Path) -> None:
    key = secrets.token_hex(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    # readable for the owner only, from the start
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(CONFIG_TEMPLATE.format(key=key))
    print(f"New config with a personal key: {path}\n")
    print("Put this line into 'export_keys' in api/config.php on the server (it is only the key's hash, so it can be")
    print("sent to whoever does that), then run pull.py again:\n")
    print(f"        '{getpass.getuser()}' => '{hashlib.sha256(key.encode()).hexdigest()}',")


def load_config(path: Path) -> dict:
    try:
        config = tomllib.loads(path.read_text(encoding="utf-8"))
        url, key = config["portal"]["url"].rstrip("/"), config["portal"]["key"]
    except tomllib.TOMLDecodeError as e:
        raise PullError(f"{path} is not valid TOML: {e}")
    except KeyError as e:
        raise PullError(f"{path}: {e} is missing")

    address = urllib.parse.urlsplit(url)
    if address.scheme != "https" and address.hostname not in ("localhost", "127.0.0.1"):
        raise PullError(f"{url}: only https, or the key and the data would travel unencrypted")

    data_dir = Path(config.get("data_dir", DATA_DIR)).expanduser().resolve()
    if git_would_track(data_dir / "raw" / "database" / "pull" / "users.jsonl"):
        raise PullError(f"git doesn't ignore {data_dir}: add it to .gitignore first, or the data could be committed")
    return {"data_dir": data_dir, "url": url, "key": key}


def git_would_track(path: Path) -> bool:
    """Whether path lies in a git repository that doesn't ignore it."""
    folder = next(p for p in path.parents if p.exists())
    try:
        result = subprocess.run(["git", "-C", str(folder), "check-ignore", "-q", str(path)], capture_output=True)
    except FileNotFoundError:
        return False        # no git on this computer
    return result.returncode == 1       # 0: ignored, 128: not in a repository


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would send the key on to another address."""

    def redirect_request(self, *args):
        return None


def server_error(body: bytes) -> str | None:
    """The reason the export gives in its last line, if it gives one."""
    try:
        return json.loads(body.strip().splitlines()[-1])["error"]
    except (ValueError, LookupError, TypeError):
        return None


def pull_portal(url: str, key: str, folder: Path) -> dict:
    """Writes one .jsonl per table into folder. Returns the server's closing line (time and rows per table)."""
    request = urllib.request.Request(f"{url}/api/export", headers={"X-Export-Key": key})
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=120)
    except urllib.error.HTTPError as e:
        hint = {
            401: "the server doesn't know this key: is its hash in 'export_keys' in api/config.php?",
            403: "no such route: are the portal's api/export.php and .htaccess deployed?",
        }.get(e.code) or server_error(e.read()) or "see the server's error log"
        raise PullError(f"{url}/api/export answered {e.code}: {hint}")
    except OSError as e:
        raise PullError(f"{url} can't be reached: {e}")

    files, counts, end = {}, {}, None
    try:
        with response:
            for line in response:
                if not line.strip():
                    continue
                item = json.loads(line)
                if "error" in item:
                    raise PullError(f"the server stopped the export: {item['error']}; nothing was kept")
                if item.get("end"):
                    end = item
                    break
                table = item["table"]
                if table not in files:
                    if not re.fullmatch(r"[a-z_]+", table):
                        raise PullError(f"unexpected table name from the server: {table!r}")
                    files[table] = open(folder / f"{table}.jsonl", "w", encoding="utf-8")
                    counts[table] = 0
                files[table].write(json.dumps(item["row"], ensure_ascii=False) + "\n")
                counts[table] += 1
    except (OSError, ValueError, KeyError, AttributeError) as e:
        raise PullError(f"the export broke off or isn't readable ({type(e).__name__}); nothing was kept")
    finally:
        for f in files.values():
            f.close()

    if end is None:
        raise PullError("the export ended early; nothing was kept. See the server's error log.")
    for table, expected in end["rows"].items():
        if counts.get(table, 0) != expected:
            raise PullError(f"{table}: {counts.get(table, 0)} rows arrived, {expected} were sent; nothing was kept")
        (folder / f"{table}.jsonl").touch()     # an empty table gets a file too
    return end


def pull(config: dict) -> Path:
    raw = config["data_dir"] / "raw" / "database"
    raw.mkdir(parents=True, exist_ok=True, mode=0o700)
    started = datetime.now(timezone.utc)
    target = raw / started.strftime("%Y-%m-%dT%H%M%SZ")

    # Under another name until everything has arrived, so every dated folder is a complete pull.
    partial = Path(tempfile.mkdtemp(prefix=".partial-", dir=raw))
    try:
        end = pull_portal(config["url"], config["key"], partial)
        manifest = {
            "pulled_at": started.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "portal": {"url": config["url"], "exported_at": end["exported_at"], "rows": end["rows"]},
        }
        (partial / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        partial.rename(target)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise

    for table, rows in end["rows"].items():
        print(f"{rows:>8}  {table}")
    print(f"\n{target}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Pulls the learning modules' data into a new dated folder.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help=f"default: {DEFAULT_CONFIG}")
    path = parser.parse_args().config.expanduser()
    os.umask(0o077)     # everything written here is for the owner only
    try:
        if path.exists():
            pull(load_config(path))
        else:
            create_config(path)
    except PullError as e:
        sys.exit(f"pull.py: {e}")


if __name__ == "__main__":
    main()
