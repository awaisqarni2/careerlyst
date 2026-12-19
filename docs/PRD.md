# Product Requirements Document (PRD) — Carrerlyst

**Project Name:** Carrerlyst (v2.3)  
**Category:** AI Career & Job-Matching Platform  
**Presenters:** Awais Qarni & Mam Iqra  

### Team

| Role | Member(s) |
|---|---|
| **Project Leader (Idea to Management)** | Awais Qarni |
| **UI/UX Designer** | Sir Sheheryar |
| **Developers** | Mam Maryam, Sir Abdal, Sir Awais |
| **PPT & Presentation** | Mam Iqra |

---

## 1. Overview & Problem Statement

Job seekers — especially students and early-career professionals in Pakistan and remote markets — face three persistent problems:
1. **Fragmented, stale listings:** Jobs and internships are scattered across LinkedIn, local Pakistani boards, and global remote sites, often with expired postings and duplicate listings.
2. **Opaque job matching:** Traditional boards flood users with irrelevant roles without explaining *why* a job fits their profile.
3. **Generic or hallucinated resumes:** Manually tailoring resumes for every role is slow, while generic AI tools often fabricate experience or break ATS formatting.

**Solution:** **Carrerlyst** is a profile-first AI career platform that aggregates live, verified job and internship feeds, ranks them using explainable matching, and auto-tailors fact-grounded, ATS-ready A4 PDF resumes in minutes.

---

## 2. Target Users

- **Students & Fresh Graduates** searching for internships and entry-level roles (Pakistan & global remote).
- **Job Seekers & Career Switchers** who want high-relevance listings and fast, job-specific resume tailoring.

---

## 3. What We Built (Core Features)

### A. Profile-First Onboarding & Local CV Import
- Guided profile setup (target role, skills, experience, education, projects, certifications, languages, work-mode preferences).
- **One-click CV Import:** Extracts text locally from PDF, DOCX, or TXT files (with optional consent-based vision extraction for scanned CVs) directly into editable profile fields. Uploaded files are not permanently stored.

### B. Live Multi-Source Job & Internship Aggregation
- Aggregates active jobs and internships from **Pakistan boards** (Mustakbil, BrightSpyre, Jobz.pk, LinkedIn Pakistan & LinkedIn Internship Posts) and **Global Remote feeds** (Remotive, We Work Remotely, Working Nomads, Jobicy, Arbeitnow, Remote OK, Himalayas, plus optional JSearch, Adzuna, Jooble, Greenhouse, Lever, and Tavily discovery).
- **Zero fabricated vacancies:** Every listing links back to the original application URL.
- **Automated Job Lifecycle:** Tracks expiry dates and freshness (72-hour confirmation window / 30-day recency window) so expired jobs are hidden from active searches while preserved for past resume history.

### C. Explainable Job Matching & Discovery
- Transparent relevance scoring based on role overlap, explicit skill mentions, experience/education evidence, and location/work-mode fit.
- Guest browsing support, keyword/mode/source filters, shareable job detail pages, and Saved Jobs.

### D. AI Resume Studio (Fact-Grounded Tailoring)
- Auto-tailors a user's resume to any specific job listing — or builds a general resume — strictly anchored to approved profile facts (preventing AI hallucinations).
- **5 Designed A4 PDF Templates:** Classic ATS, Executive, Modern, Editorial, and Swiss.
- **Interactive AI Revision:** Prompt-based edits and optional design-reference image/PDF interpretation, with selectable A4 PDF export and instant PNG preview.

### E. Secure Admin & Multi-Provider AI Control Plane
- Django Admin integration registry with **Fernet encryption at rest** for API keys (write-only, masked in UI, never exposed to frontend).
- Priority-ordered multi-provider AI fallback (**OpenAI, Groq, Gemini**) with vision-model routing and per-user daily AI usage limits.

---

## 4. How We Built It (Architecture & Tech Stack)

| Layer | Technology / Implementation |
|---|---|
| **Frontend** | React 19, Vite 6, Tailwind CSS v4, Lucide Icons, same-origin session/CSRF API |
| **Backend** | Django 5.2, Python 3.12+, Gunicorn, WhiteNoise |
| **Database** | SQLite (local development) / PostgreSQL (production via `dj-database-url`) |
| **Job Engine** | `scraper.py`, `providers.py`, `aggregation.py`, `lifecycle.py` — parallel bounded fetching, retry/backoff, SHA fingerprinting deduplication, 1-hour query cache |
| **Matching & Import** | `matching.py` (explainable scoring), `cv_import.py` (PyMuPDF + DOCX/TXT parser) |
| **Resume Engine** | `resumes.py` — ReportLab vector A4 PDF generation, PyMuPDF PNG rendering, Pillow image handling, multi-LLM prompt & vision reference pipeline |
| **Security** | `cryptography` (Fernet key encryption), Django session/CSRF auth, daily AI rate limiting |
| **Deployment** | Render Blueprint (`render.yaml` / `render.production.yaml`) with automated build script |

---

## 5. End-to-End User Flow

1. **Browse or Sign Up:** Explore live listings as a guest, or create an account.
2. **Build / Import Profile:** Upload an existing CV to auto-fill fields or enter details manually.
3. **Discover Ranked Jobs:** View deduplicated, live jobs ranked by explainable match score with direct Apply links.
4. **Tailor Resume in Studio:** Click *Tailor CV* on any job, choose one of 5 templates, and refine with AI prompts.
5. **Review & Export:** Verify factual accuracy and download a crisp, selectable A4 PDF.

---

## 6. Key Challenges & Solutions

| Challenge | How We Solved It |
|---|---|
| **Unreliable, inconsistent & expired job feeds** | Built parallel bounded adapters with retry/exponential backoff, SHA deduplication, 1-hour caching, and automated job expiry rules. |
| **AI hallucinations & broken PDF formatting** | Constrained AI prompts strictly to approved profile data, added multi-provider LLM fallback, and engineered WinAnsi-safe ReportLab A4 templates. |
| **Managing multiple AI & job API keys securely** | Implemented a Django Admin integration registry with Fernet encryption at rest and priority routing — no code changes needed to swap models. |
| **Slow manual onboarding** | Added local PDF/DOCX/TXT CV import directly into editable profile fields without persisting user files. |

---

## 7. Future Roadmap

- Email verification, password reset, and OAuth social login.
- Automated daily job-recheck scheduling and instant match alerts.
- Application status tracker (Applied, Interview, Offer) and interview prep coach.
