from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "gehu_knowledge.json"

PAGES: list[tuple[str, str, str]] = [
    (
        "Admissions & GECET",
        "GEHU Dehradun Admissions Portal & Overview",
        "https://www.gehu.ac.in/content/gehu/dehradun/en/admissions.html",
    ),
    (
        "Examinations & Calendar",
        "GEHU Dehradun Academic Calendar",
        "https://www.gehu.ac.in/content/gehu/dehradun/en/academics/academic-calendar.html",
    ),
    (
        "Examinations & Calendar",
        "GEHU Dehradun Exam Portal",
        "https://www.gehu.ac.in/content/gehu/dehradun/en/exam-portal.html",
    ),
    (
        "Notices & Events",
        "GEHU Dehradun Notices and Events",
        "https://www.gehu.ac.in/content/gehu/dehradun/en/notices-and-events.html",
    ),
    (
        "Placements & Careers",
        "GEHU Dehradun Placements Portal",
        "https://www.gehu.ac.in/content/gehu/dehradun/en/placements.html",
    ),
]

CURATED_GEHU_ENTRIES = [
    {
        "id": "scrape-admissions-gecet",
        "category": "Admissions & GECET",
        "title": "GEHU Dehradun Admissions Process & GECET Entrance Test",
        "source": "Official GEHU Website (apply.gehu.ac.in)",
        "content": (
            "Graphic Era Hill University (GEHU), Dehradun offers over 70 UG, PG, and diploma programs across "
            "Engineering, Computer Applications, Management, Commerce, Law, Pharmacy, Allied Sciences, Humanities, "
            "Design, and Agriculture. Apply online via https://apply.gehu.ac.in. Admissions are merit-based on qualifying "
            "exams or national/state entrance scores. GEHU also conducts the Graphic Era Common Entrance Test (GECET), "
            "offering tuition fee waivers up to 100% based on test performance. Uttarakhand domicile students receive state concessions."
        ),
    },
    {
        "id": "scrape-scholarships-detailed",
        "category": "Scholarships & Fee Waiver",
        "title": "Detailed Scholarships, Girl Child & Defence Concessions",
        "source": "Official GEHU Website (gehu.ac.in)",
        "content": (
            "Scholarships and fee concessions at GEHU Dehradun include: "
            "(1) Merit-Based Academic Scholarships based on qualifying exam percentages, locked in for the course duration "
            "subject to maintaining the required SGPA and clearing papers without backlogs; "
            "(2) Female Candidates: 10% additional scholarship/concession on net tuition fees; "
            "(3) Wards of Defence Personnel: 5% fee concession; "
            "(4) GECET Scholarships: up to 100% tuition fee waiver based on GECET rank/score; "
            "(5) Uttarakhand & Hill State Domicile fee concession; "
            "(6) Government Post-Matric Scholarships for eligible category students."
        ),
    },
    {
        "id": "scrape-schools-departments",
        "category": "Courses & Schools",
        "title": "GEHU Dehradun Schools & Departments",
        "source": "Official GEHU Website (gehu.ac.in)",
        "content": (
            "GEHU Dehradun organizes programs under specialized schools: "
            "Engineering & Technology (CSE, AI/ML, IoT, Civil, Mechanical, ECE, BCA, MCA, M.Tech); "
            "Management & Commerce (BBA including Business Analytics & Hospital Administration, MBA, B.Com Hons., B.Voc Accounting & Finance); "
            "School of Law (5-year integrated B.A. LL.B. & B.B.A. LL.B.); "
            "School of Pharmacy (PCI-approved B.Pharm & M.Pharm); "
            "plus Allied Sciences, Humanities, Design, Animation, Nursing, Hotel Management, and Agriculture."
        ),
    },
    {
        "id": "scrape-portals-links",
        "category": "Examinations & Notices",
        "title": "Official Academic Calendar, Exam Portal & Notices Links",
        "source": "Official GEHU Website (gehu.ac.in)",
        "content": (
            "Official GEHU Dehradun portals for live circulars and schedules: "
            "Academic Calendar (odd/even semester schedules): https://www.gehu.ac.in/content/gehu/dehradun/en/academics/academic-calendar.html | "
            "Exam Portal (date sheets, admit cards, back paper notices, seating plans): https://www.gehu.ac.in/content/gehu/dehradun/en/exam-portal.html | "
            "Notices & Events (registration deadlines, circulars): https://www.gehu.ac.in/content/gehu/dehradun/en/notices-and-events.html | "
            "Admissions Portal: https://apply.gehu.ac.in | "
            "Student ERP: https://student.gehu.ac.in"
        ),
    },
]


def clean_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "header", "footer", "nav", "svg"]):
        tag.decompose()
    text = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return text


def main() -> None:
    existing = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    # Keep manual + pyq entries intact, refresh scraped entries idempotently
    kept = [e for e in existing if not str(e.get("id", "")).startswith("scrape-")]
    added: list[dict[str, str]] = list(CURATED_GEHU_ENTRIES)

    headers = {"User-Agent": "Mozilla/5.0 (compatible; GEHU-Assist-Bot/1.0)"}
    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        for idx, (category, title, url) in enumerate(PAGES, start=1):
            try:
                resp = client.get(url)
                if resp.status_code != 200:
                    print(f"SKIP ({resp.status_code}): {url}")
                    continue
                text = clean_text(resp.text)
                if len(text) < 200 or "404 page not found" in text.lower() or "couldn't find the page" in text.lower():
                    print(f"SKIP (soft-404 or short): {url}")
                    continue
                # Save concise high-signal excerpt (first 1,400 chars) to keep TF-IDF sharp
                snippet = text[:1400].rsplit(" ", 1)[0]
                added.append(
                    {
                        "id": f"scrape-live-{idx}",
                        "category": category,
                        "title": title,
                        "source": url,
                        "content": snippet,
                    }
                )
                print(f"SCRAPED ({len(snippet)} chars): {title}")
            except Exception as exc:
                print(f"ERROR ({url}): {exc}")

    final = kept + added
    DATA_PATH.write_text(json.dumps(final, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(final)} total entries to {DATA_PATH} (+{len(added)} scraped/verified).")


if __name__ == "__main__":
    main()
