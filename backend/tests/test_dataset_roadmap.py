"""The default dataset must carry the whole BSCS roadmap for every section."""
from __future__ import annotations

import sys
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
sys.path.insert(0, str(DATA_DIR))

from real_catalog import SEMESTER_COURSES  # noqa: E402

from backend.core.loader import load_dataset  # noqa: E402

DATA = DATA_DIR / "dataset_base.json"


def _dataset():
    loaded = load_dataset(DATA)
    assert loaded.dataset is not None, loaded.report.errors
    return loaded.dataset


def _elective_codes(dataset) -> dict[str, set[str]]:
    by_section: dict[str, set[str]] = {}
    for group in dataset.elective_groups:
        code = dataset.course_by_id[group.course_id].code
        for section_id in group.member_sections:
            by_section.setdefault(section_id, set()).add(code)
    return by_section


def test_every_section_carries_the_full_roadmap() -> None:
    dataset = _dataset()
    electives = _elective_codes(dataset)
    for section in dataset.sections:
        core = {dataset.course_by_id[o.course_id].code
                for o in dataset.offerings if o.section_id == section.id}
        actual = core | electives.get(section.id, set())
        expected = set(SEMESTER_COURSES[section.semester])
        missing = expected - actual
        assert not missing, f"{section.id} is missing roadmap courses: {sorted(missing)}"


def test_no_course_is_offered_twice_to_a_section() -> None:
    dataset = _dataset()
    seen: set[tuple[str, str]] = set()
    for offering in dataset.offerings:
        if offering.section_id is None:
            continue
        key = (offering.section_id, offering.course_id)
        assert key not in seen, f"duplicate offering for {key}"
        seen.add(key)
    # Elective sessions must not repeat a course a member section already has.
    electives = _elective_codes(dataset)
    for section_id, codes in electives.items():
        core = {dataset.course_by_id[o.course_id].code
                for o in dataset.offerings if o.section_id == section_id}
        assert not (codes & core), f"{section_id} takes {sorted(codes & core)} twice"
