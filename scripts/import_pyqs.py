from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import quote

import httpx

MANIFEST_URL = "https://in-gehu.in/courses-manifest.json"
BASE_URL = "https://in-gehu.in"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
PYQS_PATH = DATA_DIR / "gehu_pyqs.json"
KNOWLEDGE_PATH = DATA_DIR / "gehu_knowledge.json"


def main() -> None:
    print(f"Fetching {MANIFEST_URL}...")
    resp = httpx.get(MANIFEST_URL, follow_redirects=True, timeout=30.0)
    resp.raise_for_status()
    manifest = resp.json()

    pdfs = manifest.get("pdfs", [])
    records: list[dict[str, str]] = []
    grouped: dict[tuple[str, str], dict[str, list[dict[str, str]]]] = defaultdict(
        lambda: defaultdict(list)
    )

    for pdf in pdfs:
        file_path = pdf.get("file_path", "")
        file_name = pdf.get("file_name", "")
        parts = [p for p in file_path.split("/") if p]
        # Examples:
        # /courses/BCA/Sem 1/C Programming/file.pdf -> course=BCA, branch="", sem=Sem 1, subj=C Programming
        # /courses/BTECH/Cse/Sem 3/Data Structures/end/file.pdf -> course=BTECH, branch=Cse, sem=Sem 3, subj=Data Structures
        # /courses/BTECH/Year 1/Sem 1/Physics/file.pdf -> course=BTECH, branch=Year 1, sem=Sem 1, subj=Physics
        course = parts[1] if len(parts) > 1 else "General"
        if len(parts) > 3 and parts[3].lower().startswith("sem"):
            branch = parts[2]
            semester = parts[3]
            subject = parts[4] if len(parts) > 5 else (parts[4] if len(parts) > 4 else semester)
        else:
            branch = ""
            semester = parts[2] if len(parts) > 2 else "General"
            subject = parts[3] if len(parts) > 4 else semester
        url = BASE_URL + quote(file_path, safe="/")

        rec = {
            "course": course,
            "branch": branch,
            "semester": semester,
            "subject": subject,
            "file_name": file_name,
            "url": url,
        }
        records.append(rec)
        group_sem = f"{branch} · {semester}" if branch else semester
        grouped[(course, group_sem)][subject].append(rec)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PYQS_PATH.write_text(
        json.dumps(records, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Saved {len(records)} PYQ records to {PYQS_PATH}")

    existing_kb = []
    if KNOWLEDGE_PATH.exists():
        existing_kb = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    # Keep non-PYQ entries intact and refresh PYQ entries idempotently
    cleaned_kb = [e for e in existing_kb if not str(e.get("id", "")).startswith("pyq-")]

    courses = sorted({r["course"] for r in records})
    cleaned_kb.append(
        {
            "id": "pyq-overview",
            "category": "PYQs & Question Papers",
            "title": "GEHU Previous Year Question Papers (PYQs) Archive",
            "source": "in-gehu.in/pyqs",
            "content": (
                f"The GEHU PYQs Archive (https://in-gehu.in/pyqs) contains {len(records)} previous year question papers "
                f"across {len(courses)} courses: {', '.join(courses)}. "
                "You can ask me for PYQs by course, semester, or subject name (for example: 'BTech Sem 3 Data Structures PYQ' or 'BCA Sem 1 PYQs') "
                "and I will return direct PDF links."
            ),
        }
    )

    for (course, semester), subjects_map in sorted(grouped.items()):
        subject_lines = []
        for subj, items in sorted(subjects_map.items()):
            sample_links = ", ".join(f"{it['file_name']} ({it['url']})" for it in items[:2])
            extra = f" (+{len(items) - 2} more)" if len(items) > 2 else ""
            subject_lines.append(f"{subj}: {sample_links}{extra}")

        slug = f"pyq-{course}-{semester}".lower().replace(" ", "-")
        cleaned_kb.append(
            {
                "id": slug,
                "category": "PYQs & Question Papers",
                "title": f"PYQs — {course} ({semester})",
                "source": "in-gehu.in/pyqs",
                "content": (
                    f"Previous Year Question Papers for {course} {semester} from in-gehu.in/pyqs. "
                    f"Subjects covered: {'; '.join(subject_lines)}."
                ),
            }
        )

    KNOWLEDGE_PATH.write_text(
        json.dumps(cleaned_kb, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"Updated {KNOWLEDGE_PATH} with {len(cleaned_kb)} total entries.")


if __name__ == "__main__":
    main()
