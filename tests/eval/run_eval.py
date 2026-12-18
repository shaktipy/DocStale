"""Manual evaluation runner for DocStale accuracy fixtures (uses GROQ_API_KEY)."""

import json
import os
import sys
import tempfile
from pathlib import Path

from docstale.change_detector import detect_changes
from docstale.config import DEFAULT_MODEL, Settings
from docstale.diff_reader import is_test_file
from docstale.doc_parser import parse_docs
from docstale.llm import GroqClient
from docstale.matcher import find_suspects
from docstale.models import ChangedFile
from docstale.verifier import verify


def _load_dotenv(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env into os.environ if not already set."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


def main() -> int:
    """Run all JSON fixtures in tests/fixtures/ and print an accuracy metrics table."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    _load_dotenv(repo_root / ".env")

    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print("Error: GROQ_API_KEY environment variable is required.", file=sys.stderr)
        return 1

    fixtures_dir = repo_root / "tests" / "fixtures"
    fixture_files = sorted(fixtures_dir.glob("*.json"))
    settings = Settings(groq_api_key=api_key, model=os.environ.get("DOCSTALE_MODEL", DEFAULT_MODEL))
    llm = GroqClient(api_key=api_key, model=settings.model)

    tp = fp = fn = tn = 0
    print("| Case | Expected | Actual | Suspect | Reason |")
    print("| --- | --- | --- | --- | --- |")

    with tempfile.TemporaryDirectory() as tmp_dir:
        for fpath in fixture_files:
            data = json.loads(fpath.read_text(encoding="utf-8"))
            file_path = data["file_path"]
            changed_files = (
                []
                if is_test_file(file_path)
                else [
                    ChangedFile(
                        path=file_path,
                        status="modified",
                        base_source=data["base_source"],
                        head_source=data["head_source"],
                    )
                ]
            )
            changes = detect_changes(changed_files)
            doc_file = Path(tmp_dir) / f"{data['name']}.md"
            doc_file.write_text(data["doc_markdown"], encoding="utf-8")
            sections = parse_docs([str(doc_file)])
            suspects = find_suspects(changes, sections)

            if suspects:
                verdicts = verify(suspects, llm, settings)
                actual_stale = any(v.stale for v in verdicts)
                reason = verdicts[0].reason.replace("\n", " ")
            else:
                actual_stale = False
                reason = "No suspect (filtered deterministically)"

            expected_stale = bool(data["expected_stale"])
            if expected_stale and actual_stale:
                tp += 1
            elif not expected_stale and actual_stale:
                fp += 1
            elif expected_stale and not actual_stale:
                fn += 1
            else:
                tn += 1

            print(
                f"| {data['name']} | {expected_stale} | {actual_stale} | "
                f"{bool(suspects)} | {reason} |"
            )

    print(f"\nSummary: TP={tp}, FP={fp}, FN={fn}, TN={tn}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
