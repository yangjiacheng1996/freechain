"""Feature demo 18: skills progressive disclosure (offline)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from _common import banner, done

from freechain.agents.middleware import SkillsMiddleware


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        skill_dir = Path(tmp, "math-skill")
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            "---\nname: math\ndescription: do math\n---\nUse mul for products.\n",
            encoding="utf-8",
        )
        banner("skills: load_skill returns full instructions; hot reload")
        mw = SkillsMiddleware(tmp)
        load_skill = next(t for t in mw.tools if t.name == "load_skill")
        body = load_skill.invoke({"name": "math"})
        print(f"  loaded: {body!r}")
        (skill_dir / "SKILL.md").write_text(
            "---\nname: math\ndescription: do math\n---\nUpdated instructions.\n",
            encoding="utf-8",
        )
        body2 = load_skill.invoke({"name": "math"})
        print(f"  after edit (hot reload): {body2!r}")
        assert body2 == "Updated instructions."
    done("18_skills")


if __name__ == "__main__":
    main()
