# Grand Hotel HK — AI Receptionist Agent & Front Desk PMS

A working Hotel Property Management System (PMS) paired with a tool-calling AI Receptionist Agent. Instead of letting an LLM guess prices or modify bookings directly, all availability checks, rate calculations, double-booking prevention, and role permissions run deterministically in Python and MySQL, while high-impact actions pause for explicit human confirmation.

## Key Features

- **Room-Type Booking**: Guests book by category (`Standard`, `Deluxe`, `Suite`); specific units are assigned automatically to avoid room conflicts.
- **4-Layer Double-Booking Prevention**: Python `[CheckIn, CheckOut)` overlap checks, MySQL `BEFORE INSERT/UPDATE` triggers, unique `IdempotencyKey` constraints, and optimistic locking (`version`).
- **Human-in-the-Loop Safety**: Category C operations (create/cancel reservation, check-in, check-out) pause at a LangGraph checkpoint for explicit **Approve / Reject** confirmation.
- **Role-Based Access & Isolation**: Separate permissions, private chat histories, and tailored notifications for **Guest**, **Receptionist**, and **Manager** roles.
- **Pluggable LLM**: Supports **Google Gemini** (`gemini-2.5-flash`) or local **Ollama** (`qwen3.5:4b`) via `.env`.

## Major Tech Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2.0, Pydantic
- **AI Agent**: LangGraph, LangChain, Google Gemini / Ollama
- **Database**: MySQL 8.0 (`hotel_hk` schema with triggers & views)
- **Frontend**: HTML5, CSS3, Vanilla JavaScript (`/pms/`)
- **Testing & Deployment**: Pytest (252 tests, 87% coverage), Docker & Docker Compose

---

## Quick Start (Fastest Mode — Docker)

1. Copy `.env.example` to `.env` and fill in `DB_PASS`, `JWT_SECRET_KEY`, and your `GOOGLE_API_KEY` (or set `MODEL_PROVIDER=ollama`):
   ```bash
   cp .env.example .env
   ```
2. Build and start both containers (App + pre-seeded MySQL 8.0):
   ```bash
   docker compose up -d --build
   ```
3. Open the application:
   - **PMS Dashboard**: `http://localhost:8000/pms/`
   - **API Docs**: `http://localhost:8000/docs`
   - **Health Check**: `http://localhost:8000/health/ready`

To stop the containers (keeping database data):
```bash
docker compose down
```

---

## Local Python Setup (Without Docker)

1. **Create & activate virtual environment**, then install dependencies:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS/Linux:
   source .venv/bin/activate

   pip install -r requirements.txt
   ```
2. **Initialize MySQL database** (`hotel_hk`):
   Run `hotel-management-database-main/00_schema.sql` through `04_seed_data.sql` in MySQL, then apply schema extensions:
   ```bash
   python scripts/apply_schema_extensions.py
   ```
3. **Configure environment**:
   Copy `.env.example` to `.env` and set your local MySQL credentials (`DB_HOST`, `DB_USERNAME`, `DB_PASS`) and LLM key. *(Never commit `.env` — it is excluded by `.gitignore`.)*
4. **Run the server**:
   ```bash
   python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```
   Open `http://127.0.0.1:8000/pms/`.

---

## Running Tests

```bash
python -m pytest tests/unit -q
```

## Project Structure

```text
├── app/                            # FastAPI backend, services, repositories, LangGraph agent
├── frontend/                       # Monochrome PMS web UI (HTML, CSS, JS)
├── hotel-management-database-main/ # Base MySQL schema, triggers, views, and seed SQL
├── scripts/                        # Schema extensions and Docker entrypoint
├── tests/                          # Unit & integration test suite (Pytest)
├── Screenshots/                    # UI & email evidence screenshots
├── Dockerfile & Dockerfile.db      # Container build recipes (App + MySQL)
├── docker-compose.yml              # One-command multi-container orchestration
├── requirements.txt                # Python dependencies
└── .env.example                    # Safe environment variable template (no secrets)
```
