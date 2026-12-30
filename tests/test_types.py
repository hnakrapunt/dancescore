import shutil
import subprocess
from pathlib import Path

import pytest

TSC = shutil.which("tsc")


@pytest.mark.skipif(not TSC, reason="needs tsc, which mise installs")
def test_the_scripts_agree_on_their_types():
    checked = subprocess.run(
        [TSC, "--build", "--pretty", "false"],
        cwd=Path(__file__).parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    assert not checked.returncode, checked.stdout
