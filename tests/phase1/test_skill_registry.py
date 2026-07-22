# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

"""SR-U-01..05: Skill Registry unit tests."""
import pytest
import textwrap
from pathlib import Path


def test_sr_u01_valid_yaml_loads_without_error():
    from registry import SkillRegistry
    r = SkillRegistry()
    r.load()
    assert len(r.all()) > 0


def test_sr_u02_execution_skill_with_full_auto_raises(tmp_path):
    bad_yaml = textwrap.dedent("""
        skill:
          name: bad_skill
          description: "dangerous"
          skill_type: execution
          agent_role: executor
          autonomy: FullAutoSandbox
    """)
    (tmp_path / "bad.yaml").write_text(bad_yaml)
    from registry import SkillRegistry
    r = SkillRegistry(skills_dir=str(tmp_path))
    with pytest.raises(AssertionError):
        r.load()


def test_sr_u03_missing_skill_type_raises(tmp_path):
    bad_yaml = textwrap.dedent("""
        skill:
          name: no_type_skill
          description: "missing type"
          agent_role: writer
    """)
    (tmp_path / "no_type.yaml").write_text(bad_yaml)
    from registry import SkillRegistry
    r = SkillRegistry(skills_dir=str(tmp_path))
    with pytest.raises(AssertionError):
        r.load()


def test_sr_u04_all_returns_registered_skills():
    from registry import SkillRegistry
    r = SkillRegistry()
    r.load()
    skills = r.all()
    assert isinstance(skills, list)
    names = [s["name"] for s in skills]
    assert "write_section" in names


def test_sr_u05_reload_is_idempotent():
    from registry import SkillRegistry
    r = SkillRegistry()
    r.load()
    count_first = len(r.all())
    r.load()
    assert len(r.all()) == count_first
