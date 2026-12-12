# GEHU Assist — Graphic Era Hill University (Dehradun) AI Chatbot

**Live Demo:** https://gehu-assist-chatbot.onrender.com

An AI-powered RAG chatbot for **Graphic Era Hill University (GEHU), Dehradun Campus (Clement Town)** that answers student & parent questions about fee structure, bus routes & fees, back paper fees, campus facilities, hostels, library, and official contacts.

## Features
- **Pre-trained GEHU Dehradun Knowledge Base** (`data/gehu_knowledge.json`)
- **Dual RAG Engine**:
  - **Gemini AI + RAG** when a `GEMINI_API_KEY` is provided (in `backend/.env` or the UI sidebar)
  - **Built-in Local TF-IDF RAG** out-of-the-box with zero API key required
- **Live Knowledge Base Trainer**:
  - Upload `.pdf`, `.txt`, `.md`, or `.json` circulars (e.g., bus route charts, fee notices)
  - Import any `gehu.ac.in` webpage URL directly
  - Add or delete custom Q&A entries from the web UI

## Quick Start

1. Install dependencies:
   ```powershell
   python -m pip install -r backend/requirements.txt
   ```

2. (Optional) Add your Gemini API key in `backend/.env` (copy from `backend/.env.example`):
   ```env
   GEMINI_API_KEY=your_key_here
   ```

3. Run the server:
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```

4. Open **http://127.0.0.1:8000** in your browser.
