#!/usr/bin/env python3
"""Files a LimeSurvey export into interapt-data/raw/limesurvey/<label>_<survey id>/<export time>.lsa (design_notes.md).

    python add_survey.py ~/Downloads/survey_archive_925571.lsa [more.lsa ...]

The export is LimeSurvey's survey archive (export menu: "Survey archive (.lsa)"): structure, responses and timings in
one file. The file is moved, not copied, so no copy of the students' answers stays in the download folder. The export
time comes from the archive itself (LimeSurvey's server time). The label (t1, t2) comes from SURVEYS in load.py; a
survey not listed there is refused until it is added.
"""

import re
import shutil
import sys
import zipfile
from pathlib import Path

from load import LIMESURVEY_DIR, survey_folder
from pull import git_would_track


def add(path: Path) -> Path:
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            structure = next((n for n in names if re.fullmatch(r"survey_\d+\.lss", n)), None)
            if structure is None or not any(n.endswith("_responses.lsr") for n in names):
                raise ValueError("no survey archive: it needs survey_<id>.lss and the responses (.lsr)")
            when = archive.getinfo(structure).date_time
    except zipfile.BadZipFile:
        raise ValueError("not a zip archive: export the 'Survey archive (.lsa)'")

    survey_id = re.search(r"\d+", structure).group()
    try:
        folder = survey_folder(survey_id)
    except KeyError as e:
        raise ValueError(e.args[0])
    target = LIMESURVEY_DIR / folder / f"{when[0]:04d}-{when[1]:02d}-{when[2]:02d}T{when[3]:02d}{when[4]:02d}.lsa"
    if git_would_track(target):
        raise ValueError(f"git doesn't ignore {target.parent}: add interapt-data/ to .gitignore first")
    if target.exists():
        if target.read_bytes() == path.read_bytes():
            path.unlink()
            return target
        raise ValueError(f"{target} exists and differs; nothing moved")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    shutil.move(path, target)
    target.chmod(0o600)
    return target


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    failed = False
    for name in sys.argv[1:]:
        try:
            print(f"{name} → {add(Path(name).expanduser())}")
        except (ValueError, OSError) as e:
            print(f"add_survey.py: {name}: {e}", file=sys.stderr)
            failed = True
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
