from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "gehu_knowledge.json"
PYQS_PATH = Path(__file__).resolve().parent.parent / "data" / "gehu_pyqs.json"
DEFAULT_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

PYQ_KEYWORDS = ("pyq", "pyqs", "previous year", "question paper", "question papers", "past paper", "past papers")


@dataclass
class RetrievedChunk:
    id: str
    title: str
    category: str
    source: str
    content: str
    score: float


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    """Split long text into overlapping chunks for accurate retrieval."""
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + chunk_size)
        if end < len(cleaned):
            last_period = cleaned.rfind(". ", start, end)
            if last_period > start + chunk_size // 2:
                end = last_period + 1
        chunks.append(cleaned[start:end].strip())
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks


class CollegeRAG:
    """Retrieval-Augmented Generation engine for GEHU Dehradun."""

    def __init__(self, data_path: Path = DATA_PATH, pyqs_path: Path = PYQS_PATH) -> None:
        self.data_path = data_path
        self.pyqs_path = pyqs_path
        self.entries: list[dict[str, Any]] = []
        self.pyqs: list[dict[str, str]] = []
        self.vectorizer: TfidfVectorizer | None = None
        self.matrix = None
        self.load()

    def load(self) -> None:
        if not self.data_path.exists():
            self.data_path.parent.mkdir(parents=True, exist_ok=True)
            self.data_path.write_text("[]", encoding="utf-8")
        self.entries = json.loads(self.data_path.read_text(encoding="utf-8"))
        if self.pyqs_path.exists():
            self.pyqs = json.loads(self.pyqs_path.read_text(encoding="utf-8"))
        else:
            self.pyqs = []
        self._rebuild_index()

    def search_pyqs(self, query: str, limit: int = 12) -> list[dict[str, str]]:
        if not self.pyqs:
            return []
        norm = query.lower().replace("b.tech", "btech").replace("b.com", "bcom").replace("b.pharm", "b pharma")
        norm = re.sub(r"(\d+)(?:st|nd|rd|th)\s*sem(?:ester)?", r"sem \1", norm)
        stop = {"pyq", "pyqs", "previous", "year", "question", "paper", "papers", "give", "me", "for", "of", "the", "in", "all", "get", "find", "show", "gehu"}
        tokens = [t for t in re.findall(r"[a-z0-9]+", norm) if t not in stop and len(t) > 1]
        if not tokens:
            return self.pyqs[:limit]

        scored: list[tuple[int, dict[str, str]]] = []
        for item in self.pyqs:
            hay = f"{item['course']} {item['semester']} {item['subject']} {item['file_name']}".lower()
            score = sum(3 if t in item["subject"].lower() else (2 if t in item["course"].lower() or t in item["semester"].lower() else 1) for t in tokens if t in hay)
            if score > 0:
                scored.append((score, item))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def save(self) -> None:
        self.data_path.parent.mkdir(parents=True, exist_ok=True)
        self.data_path.write_text(
            json.dumps(self.entries, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _rebuild_index(self) -> None:
        if not self.entries:
            self.vectorizer = None
            self.matrix = None
            return
        corpus = [
            f"{e.get('category', '')} {e.get('title', '')} {e.get('content', '')}"
            for e in self.entries
        ]
        self.vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.matrix = self.vectorizer.fit_transform(corpus)

    def add_entry(
        self,
        title: str,
        category: str,
        content: str,
        source: str = "User Added",
    ) -> list[dict[str, Any]]:
        chunks = chunk_text(content)
        added: list[dict[str, Any]] = []
        for idx, chunk in enumerate(chunks):
            suffix = f" (Part {idx + 1})" if len(chunks) > 1 else ""
            entry = {
                "id": f"custom-{uuid.uuid4().hex[:8]}",
                "category": category.strip() or "General",
                "title": f"{title.strip()}{suffix}",
                "source": source.strip() or "User Added",
                "content": chunk,
            }
            self.entries.append(entry)
            added.append(entry)
        self.save()
        self._rebuild_index()
        return added

    def delete_entry(self, entry_id: str) -> bool:
        before = len(self.entries)
        self.entries = [e for e in self.entries if e.get("id") != entry_id]
        if len(self.entries) == before:
            return False
        self.save()
        self._rebuild_index()
        return True

    def retrieve(self, query: str, top_k: int = 4) -> list[RetrievedChunk]:
        if not self.entries or self.vectorizer is None or self.matrix is None:
            return []
        q_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(q_vec, self.matrix).flatten()
        ranked_indices = scores.argsort()[::-1][:top_k]

        results: list[RetrievedChunk] = []
        for idx in ranked_indices:
            score = float(scores[idx])
            if score <= 0.03:
                continue
            item = self.entries[int(idx)]
            results.append(
                RetrievedChunk(
                    id=item["id"],
                    title=item["title"],
                    category=item["category"],
                    source=item["source"],
                    content=item["content"],
                    score=round(score, 3),
                )
            )
        return results

    @staticmethod
    def _small_talk_reply(query: str) -> str | None:
        cleaned = re.sub(r"[^a-z0-9\s]", " ", query.lower())
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned or len(cleaned.split()) > 6:
            return None

        greetings = {"hi", "hii", "hiii", "hello", "helloo", "hey", "heyy", "yo", "sup", "namaste", "good morning", "good afternoon", "good evening", "gm", "hi there", "hello there", "hey there"}
        if cleaned in greetings:
            return (
                "Hey there! 👋 I'm **GEHU Assist**, your Graphic Era Hill University (Dehradun) companion.\n\n"
                "How can I help you today? You can ask me about:\n"
                "- **Fee structure** (B.Tech, BCA, BBA, MBA, MCA, Law, Pharmacy, etc.)\n"
                "- **Bus routes & fees** across Dehradun\n"
                "- **Back paper / remedial fees** & 75% attendance rules\n"
                "- **PYQs** (say **\"I want PYQs\"** to browse by course, branch, year & semester!)\n"
                "- **Campus area, placements, hostel, library, or contacts**"
            )

        if any(p in cleaned for p in ("how are you", "how r u", "whats up", "what s up", "how is it going")):
            return (
                "I'm doing great and ready to help! 😊\n\n"
                "What would you like to know about **GEHU Dehradun** — fees, bus routes, back paper exams, placements, or PYQs?"
            )

        if cleaned in {"thanks", "thank you", "thank u", "thx", "ty", "thanks a lot", "thank you so much", "shukriya", "ok thanks", "okay thanks"}:
            return (
                "You're welcome! 😊 Let me know anytime you need help with **GEHU Dehradun** info or PYQs."
            )

        if cleaned in {"bye", "goodbye", "good bye", "see you", "see ya", "good night", "gn", "ok bye", "okay bye"}:
            return (
                "Bye! Have a great day ahead — all the best with your studies at **GEHU**! 👋"
            )

        if any(p in cleaned for p in ("who are you", "what are you", "what can you do", "help", "what do you know")):
            return (
                "I'm **GEHU Assist** — an AI chatbot built for **Graphic Era Hill University (Dehradun, Clement Town)**!\n\n"
                "I can help you with:\n"
                "- **Course fees & scholarships** (B.Tech, BCA, BBA, MBA, MCA, M.Tech, B.Com, B.Sc, BA LLB, B.Pharm)\n"
                "- **Bus routes & transport fees**\n"
                "- **Back paper fee, remedial fee & 75% attendance rules**\n"
                "- **2,625+ PYQs** (say **\"I want PYQs\"** to open the interactive folder picker)\n"
                "- **Campus facilities, sports, hostel, library, placements & official contacts**"
            )

        return None

    def answer(
        self,
        query: str,
        history: list[dict[str, str]] | None = None,
        api_key: str | None = None,
    ) -> dict[str, Any]:
        small_talk = self._small_talk_reply(query)
        if small_talk:
            return {
                "answer": small_talk,
                "sources": [],
                "mode": "local-rag",
            }

        retrieved = self.retrieve(query, top_k=4)
        is_pyq = any(k in query.lower() for k in PYQ_KEYWORDS)
        pyq_hits = self.search_pyqs(query, limit=10) if is_pyq else []
        key = (api_key or os.getenv("GEMINI_API_KEY") or "").strip()

        sources = [
            {
                "id": c.id,
                "title": c.title,
                "category": c.category,
                "source": c.source,
                "score": c.score,
            }
            for c in retrieved
        ]
        if pyq_hits:
            sources.insert(
                0,
                {
                    "id": "pyq-archive",
                    "title": f"PYQs Archive ({len(pyq_hits)} matching PDFs)",
                    "category": "PYQs & Question Papers",
                    "source": "in-gehu.in/pyqs",
                    "score": 1.0,
                },
            )

        if key:
            try:
                gemini_reply = self._ask_gemini(query, retrieved, history or [], key, pyq_hits=pyq_hits)
                return {
                    "answer": gemini_reply,
                    "sources": sources,
                    "mode": "gemini",
                }
            except Exception as exc:
                fallback = self._local_answer(query, retrieved, pyq_hits=pyq_hits)
                return {
                    "answer": (
                        f"{fallback}\n\n"
                        f"_Note: Gemini API call failed ({exc}), so I answered using the built-in local knowledge search._"
                    ),
                    "sources": sources,
                    "mode": "local-rag",
                }

        return {
            "answer": self._local_answer(query, retrieved, pyq_hits=pyq_hits),
            "sources": sources,
            "mode": "local-rag",
        }

    def _ask_gemini(
        self,
        query: str,
        retrieved: list[RetrievedChunk],
        history: list[dict[str, str]],
        api_key: str,
        pyq_hits: list[dict[str, str]] | None = None,
    ) -> str:
        from google import genai
        from google.genai import types

        context_blocks = "\n\n".join(
            f"[{c.category} — {c.title} | Source: {c.source}]\n{c.content}"
            for c in retrieved
        ) or "No matching records found in the local knowledge base."

        if pyq_hits:
            pyq_text = "\n".join(
                f"- {p['course']} | {p['semester']} | {p['subject']} | {p['file_name']}: {p['url']}"
                for p in pyq_hits
            )
            context_blocks = f"[Matching PYQ PDFs from in-gehu.in/pyqs]\n{pyq_text}\n\n{context_blocks}"

        recent_history = "\n".join(
            f"{m.get('role', 'user').capitalize()}: {m.get('content', '')}"
            for m in history[-6:]
        )

        system_instruction = (
            "You are the official AI Student Assistant for Graphic Era Hill University (GEHU), "
            "Dehradun Campus (Bell Road, Clement Town, Dehradun – 248002). "
            "Answer student and parent questions clearly, concisely, and accurately using the provided context. "
            "Format fees, routes, and steps cleanly with bullet points. "
            "If a detail varies by semester/batch or is not in the context, state that honestly and direct the user "
            "to the Student ERP (student.gehu.ac.in), official website (gehu.ac.in), or helpline (1800 890 6027)."
        )

        prompt = (
            f"Retrieved GEHU Knowledge Context:\n{context_blocks}\n\n"
            f"Recent Conversation:\n{recent_history or 'None'}\n\n"
            f"Student Question: {query}"
        )

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=DEFAULT_GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3,
            ),
        )
        return (response.text or "").strip() or self._local_answer(query, retrieved)

    @staticmethod
    def _local_answer(
        query: str,
        retrieved: list[RetrievedChunk],
        pyq_hits: list[dict[str, str]] | None = None,
    ) -> str:
        if pyq_hits:
            lines = ["### Matching GEHU Previous Year Question Papers (PYQs)"]
            for p in pyq_hits:
                lines.append(
                    f"- **{p['course']} · {p['semester']} · {p['subject']}** — `{p['file_name']}`: {p['url']}"
                )
            lines.append("\n_Source: https://in-gehu.in/pyqs_")
            return "\n".join(lines)

        if not retrieved:
            return (
                "I couldn't find an exact match for that in my current GEHU Dehradun knowledge base.\n\n"
                "You can:\n"
                "- Ask about **fee structure** (B.Tech, BCA, BBA, MBA, MCA, M.Tech, B.Com, B.Sc, BA LLB, B.Pharm), **bus routes & fees**, **back paper / remedial fees**, **75% attendance rules**, **placements**, **campus area & sports**, **hostel**, or **ERP/contacts**.\n"
                "- Upload a GEHU circular/PDF or add a `gehu.ac.in` link in the **Knowledge Base** tab to teach me!\n"
                "- Or check the official GEHU website (`https://www.gehu.ac.in`) / Student ERP (`https://student.gehu.ac.in`)."
            )

        top_score = retrieved[0].score
        focused = [
            chunk
            for idx, chunk in enumerate(retrieved)
            if idx == 0 or (chunk.score >= top_score * 0.65 and chunk.score >= 0.12)
        ][:2]

        lines = []
        for chunk in focused:
            lines.append(f"### {chunk.title}")
            lines.append(chunk.content)
            lines.append(f"_Source: {chunk.source}_")
            lines.append("")
        return "\n".join(lines).strip()
