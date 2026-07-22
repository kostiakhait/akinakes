# Akinakes -- Copyright (c) 2026 Konstantin Khait. Licensed under the MIT License.

import subprocess
import sys

try:
    import yaml
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "pyyaml"])
    import yaml

from pathlib import Path
from typing import Dict, Any, Optional

VALID_TYPES = {"readOnly", "proposal", "execution", "ingestion", "analysis"}
RESTRICTED_AUTONOMY = {"AutoWithinPolicy", "FullAutoSandbox"}
RESTRICTED_TYPES = {"execution", "ingestion"}
MAX_CHAIN_DEPTH = 10


class SkillRegistry:
    def __init__(self, skills_dir: str = None):
        self._skills: Dict[str, Any] = {}
        self._dir = Path(skills_dir) if skills_dir else Path(__file__).parent / "skills"

    def load(self) -> None:
        for yaml_file in sorted(self._dir.glob("*.yaml")):
            with open(yaml_file) as f:
                data = yaml.safe_load(f)
            skill = data["skill"]
            self._validate(skill, yaml_file.name)
            self._skills[skill["name"]] = skill

    def _validate(self, skill: dict, filename: str) -> None:
        assert "name" in skill, f"{filename}: missing 'name'"
        assert "skill_type" in skill, f"{filename}: missing 'skill_type'"
        assert skill["skill_type"] in VALID_TYPES, \
            f"{filename}: unknown skill_type '{skill['skill_type']}'"
        if skill["skill_type"] in RESTRICTED_TYPES:
            assert skill.get("autonomy") not in RESTRICTED_AUTONOMY, \
                f"{filename}: {skill['skill_type']} skill cannot have autonomy '{skill.get('autonomy')}'"
        allowed_after = skill.get("allowed_after")
        if allowed_after is not None:
            for t in allowed_after:
                assert t in VALID_TYPES, \
                    f"{filename}: unknown type '{t}' in allowed_after"

    def validate_chain(self, skill_names: list, max_depth: int = MAX_CHAIN_DEPTH) -> tuple:
        """Validate a proposed skill chain. Returns (ok: bool, reason: str)."""
        if len(skill_names) > max_depth:
            return False, f"chain depth {len(skill_names)} exceeds max {max_depth}"
        for i, name in enumerate(skill_names):
            skill = self.get(name)
            if skill is None:
                return False, f"skill '{name}' is not registered"
            allowed_after = skill.get("allowed_after")
            if allowed_after is not None and i > 0:
                prev = self.get(skill_names[i - 1])
                prev_type = prev["skill_type"] if prev else None
                if prev_type not in allowed_after:
                    return False, (
                        f"skill '{name}' (allowed_after={allowed_after}) "
                        f"cannot follow '{skill_names[i - 1]}' (type={prev_type})"
                    )
        return True, ""

    def get(self, name: str) -> Optional[dict]:
        return self._skills.get(name)

    def all(self) -> list:
        return list(self._skills.values())


registry = SkillRegistry()
registry.load()
