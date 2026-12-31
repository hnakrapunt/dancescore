"""Regenerate the published JSON Schemas from the figure libraries the compiler loads."""

from io import StringIO
from pathlib import Path

from ruamel.yaml import YAML

from dancescore.library import Library
from dancescore.schema import library_schema, published_schema

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = {
    "dance.schema.yaml": lambda: published_schema(Library()),
    "library.schema.yaml": lambda: library_schema(Library()),
    # An example of a dance schema that includes a local figure library.
    "custom.schema.yaml": lambda: published_schema(
        Library([ROOT / "docs/custom-library/local.figures.yaml"])
    ),
}


def schema_text(schema):
    yaml = YAML()
    yaml.width = 120
    yaml.representer.ignore_aliases = lambda _: True
    yaml.indent(mapping=2, sequence=4, offset=2)
    stream = StringIO()
    yaml.dump(schema, stream)
    return stream.getvalue()


if __name__ == "__main__":
    for name, schema in SCHEMAS.items():
        (ROOT / "schemas" / name).write_text(schema_text(schema()))
        print(ROOT / "schemas" / name)
