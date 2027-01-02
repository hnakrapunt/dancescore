import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from build_app import TUNES, tune_library


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_library_of_tunes_is_what_its_midi_files_say(tmp_path):
    """The folder is the list: a tune is in it by its file, under the title written there."""
    assert tune_library(tmp_path) == {}
    path = tmp_path / "bluebird.mid"
    shutil.copy(ROOT / "tests/dances/tunes/orchard-air.mid", path)
    before = tune_library(tmp_path)[TUNES + "bluebird.mid"]
    measure = before.pop("measure")
    assert before == {"title": "Orchard Air", "file": "bluebird.mid"}
    assert measure == {"bar": 4, "beats": 32, "lead": 0, "pace": 120, "halves": True}
    # Marked again, the file has the new title alone.
    for title in ("A Long Name to Be Replaced", "L’Oiseau Gaspé"):
        command = ["node", ROOT / "tools/mark_tune.mjs", path, title, "4", "112"]
        subprocess.run(command, check=True)
        assert tune_library(tmp_path)[TUNES + "bluebird.mid"]["title"] == title
    assert b"Long Name" not in path.read_bytes()
    (tmp_path / "untitled.mid").write_bytes(b"MThd\0\0\0\x06\0\1\0\1\1\xe0MTrk\0\0\0\4\0\xff\x2f\0")
    with pytest.raises(ValueError, match="untitled.mid: give it a title and count one"):
        tune_library(tmp_path)
