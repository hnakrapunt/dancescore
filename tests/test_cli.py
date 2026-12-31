from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from dancescore.cli import main
from dancescore.library import Library
from dancescore.schema import published_schema

LIBRARY = Library()
SCHEMA = Draft7Validator(published_schema(LIBRARY))


def fits(**dance):
    return SCHEMA.is_valid({"format": "dancescore/0.1", "title": "Try", **dance})


@pytest.mark.parametrize("formation", LIBRARY.formations)
def test_the_schema_offers_a_formation_only_the_figures_danced_in_it(formation):
    for name in LIBRARY.figures:
        danced = formation in LIBRARY.danced_in(name)
        own = LIBRARY.figures[name].get("defaults", {}).items()
        for step in (name, *({name: {key: value}} for key, value in own)):
            assert fits(formation=formation, sequence=[step]) == danced, step
            sections = [{"label": "A", "sequence": [step]}]
            assert fits(formation=formation, sections=sections) == danced, step


def test_the_schema_knows_how_many_couples_a_formation_and_its_figures_take():
    for name, formation in LIBRARY.formations.items():
        fixed, fewest = formation.get("couples"), formation["fewest"]
        for couples in range(2, 7):
            allowed = couples == fixed if fixed else couples >= fewest
            assert fits(formation=name, couples=couples, sequence=["wait"]) == allowed
    for name in LIBRARY.figures:
        fewest = LIBRARY.fewest_for([name])
        for formation in LIBRARY.danced_in(name):
            if fewest > 2 and "couples" not in LIBRARY.formations[formation]:
                assert not fits(formation=formation, couples=fewest - 1, sequence=[name])
                assert fits(formation=formation, couples=fewest, sequence=[name])


def test_a_dance_that_names_no_formation_is_checked_against_the_default():
    assert fits(sequence=["circle-left"]) and not fits(sequence=["trade-sides"])


def written(folder, name, *lines):
    folder.joinpath(name).write_text("\n".join(lines) + "\n")


DANCE = ("format: dancescore/0.1", "title: Try", "sequence:")


def test_the_check_names_the_file_and_line_of_each_mistake(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    Path("more").mkdir()
    written(tmp_path, "good.dance.yaml", *DANCE, "  - circle-left")
    written(tmp_path, "more/order.dance.yaml", *DANCE, "  - circle-left", "  - line-up-and-back")
    written(tmp_path, "broken.dance.yaml", *DANCE, "  - [circle-left")
    written(tmp_path, "own.figures.yaml", "format: dancescore-library/0.1", "id: own/1", "x: 1")
    assert main(["check", ".", "gone.dance.yaml"]) == 1
    said = capsys.readouterr()
    found = said.out.splitlines()
    assert len(found) == 4 and not any(str(tmp_path) in line for line in found)
    for start in ("more/order.dance.yaml:5:", "broken.dance.yaml:", "own.figures.yaml: "):
        assert any(line.startswith(start) for line in found), start
    assert found[-1] == "gone.dance.yaml: No such file or directory"
    assert "5 checked, 4 with" in said.err


def test_the_check_passes_a_sound_dance_and_wants_something_to_look_at(tmp_path, capsys):
    with pytest.raises(SystemExit) as nothing:
        main(["check", str(tmp_path)])
    assert nothing.value.code == 2
    written(tmp_path, "good.dance.yaml", *DANCE, "  - circle-left")
    assert main(["check", str(tmp_path)]) == 0
    assert not capsys.readouterr().out
