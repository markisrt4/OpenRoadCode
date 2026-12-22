"""Keep the ORC stylesheet contract in addition to Forge's generic legend check."""

from pathlib import Path

from forge_ci_engine.check_mermaid_legends import MERMAID_FENCE, iter_markdown


def main() -> int:
    """Require the combined class used by ORC and the documentation site."""
    root = Path(__file__).resolve().parents[1]
    missing = []
    for path in iter_markdown(root):
        text = path.read_text(encoding="utf-8")
        if MERMAID_FENCE in text and 'class="forge-diagram-legend orc-diagram-legend"' not in text:
            missing.append(path.relative_to(root))
    for path in sorted(missing):
        print(f"{path}: missing combined Forge and ORC diagram legend")
    return int(bool(missing))


if __name__ == "__main__":
    raise SystemExit(main())
