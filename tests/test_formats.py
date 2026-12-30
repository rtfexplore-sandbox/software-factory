"""The format reference and its example file must not drift apart."""

import re
from pathlib import Path

FORMATS = Path(__file__).resolve().parent.parent / "formats"


def test_brd_example_file_is_the_example_in_the_reference():
    reference = (FORMATS / "brd.md").read_text(encoding="utf-8")
    examples = re.findall(r"^````markdown\n(.*?)^````$", reference, re.M | re.S)
    assert len(examples) == 1
    example = (FORMATS / "brd-example.md").read_text(encoding="utf-8")
    assert example == examples[0]
