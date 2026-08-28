from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "phoenix-video-remake"


def test_required_files_exist():
    required = [
        SKILL / "SKILL.md",
        SKILL / "agents" / "openai.yaml",
        SKILL / "references" / "analysis-method.md",
        SKILL / "references" / "provider-routing.md",
        SKILL / "references" / "output-contract.md",
        SKILL / "references" / "safety-and-authority.md",
        SKILL / "scripts" / "diagnose_environment.ps1",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    assert not missing, f"Missing required files: {missing}"


def test_skill_frontmatter_and_links():
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\n")
    assert re.search(r"^name:\s+phoenix-video-remake$", text, re.MULTILINE)
    description = re.search(r"^description:\s+(.+)$", text, re.MULTILINE)
    assert description and "reference" in description.group(1).lower()
    assert "[TODO" not in text

    linked = re.findall(r"\]\((references/[^)]+)\)", text)
    assert linked
    for relative in linked:
        assert (SKILL / relative).is_file(), f"Broken reference: {relative}"


if __name__ == "__main__":
    test_required_files_exist()
    test_skill_frontmatter_and_links()
    print("Phoenix-Video-Remake structure tests passed")
