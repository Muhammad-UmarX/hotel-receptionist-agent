# 🏨 Hotel Receptionist AI Agent Backend

[![Python Version](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.14-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.2.70+-orange.svg)](https://langchain-ai.github.io/langgraph/)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0+-red.svg)](https://www.sqlalchemy.org/)
[![MySQL](https://img.shields.io/badge/MySQL-8.0+-00758F.svg)](https://www.mysql.com/)
[![Tests](https://img.shields.io/badge/tests-252%20passed-brightgreen.svg)](tests/)
[![Coverage](https://img.shields.io/badge/coverage-87%25-brightgreen.svg)](htmlcov/index.html)
[![Code Style: Ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

A modular, production-ready AI hotel receptionist backend designed for real hotel operations. Built with **FastAPI**, **LangGraph**, **SQLAlchemy 2.0**, and **MySQL**, it provides natural conversational guest interaction, hotel FAQ grounding, automated availability quotes, booking lifecycle management, housekeeping workflows, and strict role-based access control (RBAC).

---

## 📑 Table of Contents

- [Key Architectural Highlights](#-key-architectural-highlights)
- [System Architecture](#-system-architecture)
- [Safety & Human-in-the-Loop Model](#-safety--human-in-the-loop-model)
- [Role-Based Access Control (RBAC)](#-role-based-access-control-rbac)
- [State Machines & Lifecycles](#-state-machines--lifecycles)
- [Database Schema & Extensions](#-database-schema--extensions)
- [Tool Inventory](#-tool-inventory)
- [API Endpoints](#-api-endpoints)
- [Installation & Quickstart](#-installation--quickstart)
- [Environment Configuration](#-environment-configuration)
- [Database Setup & Migrations](#-database-setup--migrations)
- [Running the Server](#-running-the-server)
- [Testing Runbook](#-testing-runbook)
- [Production Hardening & Operations](#-production-hardening--operations)
- [Future Extensions](#-future-extensions)

---

## 🌟 Key Architectural Highlights

1. **Zero LLM Business Logic**: The LLM is never trusted to calculate room rates, modify database records directly, or enforce authorization. All domain calculations, booking overlaps, cancellations, and state transitions are executed by deterministic Python services.
2. **Deterministic Safety Guardrails**: Tools are strictly segregated into **Category A** (read-only), **Category B** (operational writes), and **Category C** (high-impact actions like bookings and cancellations). Category C tools trigger **LangGraph human-in-the-loop approval interrupts**.
3. **Idempotency Guarantee**: All reservation requests support client-supplied `Idempotency-Key` headers (persisted to MySQL with unique constraints) to prevent double-booking on network retries.
4. **Optimistic Locking**: Critical tables utilize version counters to protect against concurrent update anomalies.
5. **Pluggable Model Provider**: Seamlessly switch between **Google Gemini** (`gemini-2.0-flash`) and **OpenAI** (`gpt-4o`) via configuration.
6. **Thread Continuity & Persistence**: Multi-turn conversation state is preserved per thread using LangGraph checkpointers (`memory` or `sqlite`).

---

## 🏛️ System Architecture

The application enforces a strict unidirectional layered flow:

```mermaid
flowchart TD
    Client["Client (Web / Mobile / Future Voice)"] -->|HTTP / JSON| API["FastAPI Router (/api/v1)"]
    API -->|Authenticate & Inject Context| Sec["Security Layer (JWT / Actor RBAC)"]
    Sec -->|Validate Payload| DTO["Pydantic Schemas"]

    subgraph DirectAPI ["Direct REST Flow"]
        DTO -->|Direct Service Call| SvcDirect["Domain Services"]
    end

    subgraph AgenticFlow ["Conversational Agent Flow"]
        DTO -->|Invoke Thread| LG["LangGraph Workflow"]
        LG -->|Reason / Select Tool| LLM["Chat Model (Gemini / OpenAI)"]
        LLM -->|Proposed Tool Call| Guard["Safety Guardrail Boundary"]
        Guard -->|Category C: Interruption| Checkpoint["Pending Approval Interrupt"]
        Guard -->|Category A / B: Approved| Tools["Agent Tools"]
        Tools -->|Execute| SvcAgent["Domain Services"]
    end

    SvcDirect --> Repos["SQLAlchemy Repositories"]
    SvcAgent --> Repos
    Repos -->|Connection Pool| MySQL[("MySQL Database: hotel_hk")]

    Checkpoint -.->|Resume via /chat/approve| LG
```

### Module Responsibilities

| Directory | Layer | Purpose |
| :--- | :--- | :--- |
| `app/core/` | Core Infrastructure | Validated settings (`config.py`), domain exceptions (`exceptions.py`), JWT security & Actor context (`security.py`), structured JSON logging (`logging.py`). |
| `app/domain/` | Domain Rules | Pure business rules, rate calculation logic, cancellation policies, and domain enums. Completely decoupled from external frameworks. |
| `app/db/` | Persistence | SQLAlchemy 2.0 ORM models, session factories, connection pooling, and CRUD repository classes. |
| `app/services/` | Business Services | High-level orchestrators for reservations, room inventory, check-in/out, guests, housekeeping, hotel info, and reporting. |
| `app/agent/` | Agentic Workflow | LangGraph state graph definition, prompt templates, tool definitions, tool authorization, and interrupt mechanics. |
| `app/schemas/` | DTOs | Request and response Pydantic models with unified response envelopes. |
| `app/api/` | Presentation | FastAPI endpoints, dependency injection (`dependencies.py`), error handlers (`errors.py`), and routers. |

---

## 🛡️ Safety & Human-in-the-Loop Model

Every tool registered in `app/agent/tools.py` belongs to one of three safety categories:

```mermaid
graph TD
    A[Agent Proposes Tool Call] --> B{Safety Category?}
    B -->|Category A: Read-Only| C[Auto-Execute]
    B -->|Category B: Low-Risk Write| D{Actor Has Role?}
    D -->|Yes| C
    D -->|No| E[Raise Authorization Error]
    B -->|Category C: High-Impact Write| F[Trigger LangGraph Interrupt]
    F --> G[Return pending_approval to Client]
    G --> H{User Action}
    H -->|Approve via /chat/approve| I[Resume & Execute Tool]
    H -->|Reject via /chat/approve| J[Resume & Inject Cancellation Feedback]
    C --> K[Return Grounded Answer]
    I --> K
    J --> K
```

- **Category A (Read-Only / Safe)**:
  - Examples: `get_hotel_faq`, `search_available_rooms`, `get_reservation_details`, `get_room_details`.
  - Behavior: Always safe; executed immediately.
- **Category B (Low-Risk Operational Mutation)**:
  - Examples: `create_cleaning_task`, `log_maintenance_request`.
  - Behavior: Auto-executed provided the caller holds the appropriate role (`staff` / `manager`).
- **Category C (High-Impact / Financial Mutation)**:
  - Examples: `create_reservation`, `cancel_reservation`, `check_in_guest`, `check_out_guest`.
  - Behavior: Interrupted immediately by `app/agent/graph.py`. The agent state pauses at the checkpoint and returns a `pending_approval` object containing the tool name, arguments, and required confirmation details.
  - The client displays the proposal to the user. Upon confirmation, `POST /api/v1/chat/approve` resumes execution.

---

## 👥 Role-Based Access Control (RBAC)

The application enforces fine-grained permissions based on the caller's verified `Actor`:

| Role | Permitted Actions |
| :--- | :--- |
| **`guest`** | Search hotel policies and FAQs, query room availability and rates, view own reservations, create own reservations, cancel own reservations. |
| **`receptionist`** | All guest permissions + view any reservation, check-in guests, check-out guests, update room status (`AVAILABLE`, `DIRTY`, `CLEANING`), schedule housekeeping cleaning tasks, log maintenance requests. |
| **`manager`** | All receptionist permissions + generate daily occupancy and revenue reports, assign staff to tasks, view full audit logs. |
| **`system`** | Internal background jobs and scheduled reconciliations. |

Tokens are standard JWTs issued via `POST /api/v1/auth/token`. For local rapid prototyping, `DEV_AUTH_ENABLED=true` enables test headers (`X-Dev-Actor-Id`, `X-Dev-Role`), which are strictly rejected when `APP_ENV=production`.

---

## 🔄 State Machines & Lifecycles

### Booking Lifecycle

```mermaid
stateDiagram-v2
    [*] --> RESERVED : create_reservation
    RESERVED --> CHECKED_IN : check_in_guest (sets Room to OCCUPIED)
    RESERVED --> CANCELLED : cancel_reservation (applies refund policy)
    RESERVED --> NO_SHOW : audit_reconciliation
    CHECKED_IN --> CHECKED_OUT : check_out_guest (sets Room to DIRTY)
    CHECKED_OUT --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
```

### Room Inventory Lifecycle

```mermaid
stateDiagram-v2
    [*] --> AVAILABLE
    AVAILABLE --> OCCUPIED : Guest Check-In
    OCCUPIED --> DIRTY : Guest Check-Out
    DIRTY --> CLEANING : Cleaning Task Assigned
    CLEANING --> AVAILABLE : Cleaning Task Completed
    AVAILABLE --> MAINTENANCE : Maintenance Request Logged
    DIRTY --> MAINTENANCE : Maintenance Needed
    MAINTENANCE --> DIRTY : Maintenance Repaired
```

---

## 🗄️ Database Schema & Extensions

The system operates against MySQL using the `hotel_hk` schema, augmented with production extensions via [`scripts/apply_schema_extensions.py`](file:///x:/LangGraph/Projects/hotel_receptionist/scripts/apply_schema_extensions.py).

```
├── CUSTOMER              (Guest profile: customer_id, name, email, phone, government_id)
├── ROOM                  (Inventory: room_id, room_no, room_type_id, status, price)
├── ROOM_TYPE             (Metadata: type_name, max_occupancy, description, base_price)
├── BOOKING               (Core booking record:
│                          ├── booking_id, customer_id, room_id, check_in, check_out, status
│                          ├── BookingRef          [Extension: Unique human code HK-YYYYMM-XXXXX]
│                          ├── CheckedIn_at        [Extension: Actual check-in timestamp]
│                          ├── CheckedOut_at       [Extension: Actual check-out timestamp]
│                          ├── Notes               [Extension: Special guest requests]
│                          ├── IdempotencyKey      [Extension: Unique UUID for idempotency]
│                          └── version             [Extension: Optimistic locking counter])
├── PAYMENT               (Transactions: payment_id, booking_id, amount, status, payment_date)
├── STAFF                 (Employees: staff_id, name, role, email)
├── CLEANING_TASK         (Housekeeping: task_id, room_id, assigned_staff_id, status, scheduled_date)
├── MAINTENANCE_REQUEST   (Repairs: request_id, room_id, reported_by, description, status)
└── HOTEL_INFO            [Extension: Key-value configuration for policies, FAQ, amenities]
```

---

## 🧰 Tool Inventory

| Tool Name | Category | Min Role | Description |
| :--- | :---: | :---: | :--- |
| `get_hotel_faq` | **A** | `guest` | Query hotel policies, check-in times, wifi details, and amenities grounded from `HOTEL_INFO`. |
| `search_available_rooms` | **A** | `guest` | Search rooms available for a date range with real-time rate calculations and capacity checks. |
| `get_room_details` | **A** | `guest` | Retrieve detailed specifications and amenities for a specific room or room number. |
| `get_reservation_details`| **A** | `guest` | Retrieve a booking by its reference code (`HK-XXXX`) or booking ID (ownership enforced). |
| `create_reservation` | **C** | `guest` | Reserve an available room. *(Requires human approval interrupt; supports idempotency).* |
| `cancel_reservation` | **C** | `guest` | Cancel an active booking and compute cancellation fees / refund. *(Requires human approval interrupt).* |
| `check_in_guest` | **C** | `receptionist`| Check in a guest on their arrival date. Sets room to `OCCUPIED`. *(Requires human approval).* |
| `check_out_guest` | **C** | `receptionist`| Settle and check out a guest. Automatically transitions room to `DIRTY`. *(Requires human approval).* |
| `create_cleaning_task` | **B** | `receptionist`| Dispatch a housekeeping cleaning task for a dirty or requested room. |
| `log_maintenance_request`| **B** | `receptionist`| Report a facility or amenity issue in a room, flagging it for engineering. |

---

## 🌐 API Endpoints

All responses are wrapped in a standard JSON envelope:
`{"success": true, "data": ..., "error": null, "metadata": {"request_id": "...", "timestamp": "..."}}`.

### Authentication & Meta
- `POST /api/v1/auth/token`: Issue a JWT access token for a guest or staff member.
- `GET /health`: Liveness probe (checks if process is running).
- `GET /health/ready`: Readiness probe (verifies live MySQL database connectivity).

### Conversational AI Receptionist
- `POST /api/v1/chat`: Send a conversational message. Returns the agent's grounded answer or a `pending_approval` object.
- `POST /api/v1/chat/approve`: Resume an interrupted conversation with an `approve` or `reject` decision.
- `GET /api/v1/chat/history/{thread_id}`: Retrieve message history for a conversation thread.

### Rooms & Inventory
- `GET /api/v1/rooms`: List rooms with optional status or type filtering.
- `GET /api/v1/rooms/availability`: Find available rooms for date range and guest count with price quotes.
- `GET /api/v1/rooms/{room_id}`: Get room details.

### Reservations
- `POST /api/v1/reservations`: Create a reservation directly (supports `Idempotency-Key` header).
- `GET /api/v1/reservations/{booking_id}`: Get reservation details (scoped by actor).
- `POST /api/v1/reservations/{booking_id}/cancel`: Cancel a reservation and calculate refund.

### Hotel Operations (Staff Only)
- `POST /api/v1/operations/check-in`: Process guest check-in.
- `POST /api/v1/operations/check-out`: Process guest check-out.
- `GET /api/v1/operations/daily-report`: Generate daily occupancy, check-in/out, and revenue metrics.
- `PATCH /api/v1/operations/rooms/{room_id}/status`: Manually update room status.
- `POST /api/v1/operations/maintenance`: Log a maintenance request.

---

## 🚀 Installation & Quickstart

### Prerequisites
- **Python**: 3.11, 3.12, or 3.14
- **MySQL**: 8.0+ running on `localhost:3306` (or configured host)
- **Virtual Environment Tool**: `venv` or `uv`

### 1. Clone & Set Up Virtual Environment

```bash
cd x:/LangGraph/Projects/hotel_receptionist

# Create virtual environment
python -m venv hra_venv

# Activate on Windows (PowerShell)
.\hra_venv\Scripts\Activate.ps1

# Activate on Linux/macOS
# source hra_venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -e .
```

---

## ⚙️ Environment Configuration

Copy the example environment template:

```bash
cp .env.example .env
```

Configure your `.env` settings:

```ini
# Application
APP_NAME=Hotel Receptionist Agent
APP_ENV=development
DEBUG=true
LOG_LEVEL=INFO
LOG_FILE=logs/app.log
CORS_ORIGINS=http://localhost:3000,http://localhost:5173

# Database (MySQL)
DB_HOST=localhost
DB_PORT=3306
DB_USERNAME=root
DB_PASS=your_mysql_password
DB_NAME=hotel_hk
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20
DB_POOL_TIMEOUT=30
DB_ECHO=false

# Authentication
JWT_SECRET_KEY=generate_a_secure_random_256_bit_secret_key
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60
DEV_AUTH_ENABLED=true

# Model Provider (google_gemini or openai)
MODEL_PROVIDER=google_gemini
GOOGLE_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.0-flash

# LangGraph Agent
AGENT_MAX_STEPS=25
AGENT_TOOL_TIMEOUT_SECONDS=30
CHECKPOINTER_TYPE=memory
```

---

## 🗃️ Database Setup & Migrations

Ensure your MySQL instance has the base `hotel_hk` database installed. Then run the schema extension script to create the necessary indexes, idempotency columns, and seed the `HOTEL_INFO` FAQ tables:

```bash
python scripts/apply_schema_extensions.py
```

*This script is fully idempotent and safe to re-run at any time.*

---

## Running the Server

Start the FastAPI application and PMS UI with Uvicorn:

```powershell
.venv\Scripts\python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Hotel PMS Dashboard & UI**: [http://127.0.0.1:8000/pms/](http://127.0.0.1:8000/pms/) (or [http://127.0.0.1:8000/dashboard](http://127.0.0.1:8000/dashboard))
- **Interactive Swagger UI**: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Alternative ReDoc UI**: [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- **Health Check**: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- **Readiness Check**: [http://127.0.0.1:8000/health/ready](http://127.0.0.1:8000/health/ready)

---

## 🧪 Testing Runbook

The project includes an automated test suite comprising **252 tests** across unit, repository, and API integration layers.

### Run All Tests

```bash
hra_venv\Scripts\python.exe -m pytest tests/ -p no:langsmith
```

### Run Unit Tests with Coverage Report

```bash
hra_venv\Scripts\python.exe -m pytest tests/unit/ -p no:langsmith --cov=app --cov-report=term-missing
```

### Run Integration Tests Against MySQL

```bash
hra_venv\Scripts\python.exe -m pytest tests/integration/ -p no:langsmith
```

*(Integration tests automatically wrap every test in a transaction that is rolled back upon completion, leaving your live MySQL database pristine).*

### Code Quality & Linting

```bash
# Check code style and rules
hra_venv\Scripts\python.exe -m ruff check app tests

# Check code formatting
hra_venv\Scripts\python.exe -m ruff format --check app tests
```

---

## 🔒 Production Hardening & Operations

When transitioning this backend to a live production environment:

1. **Disable Development Authentication**:
   Set `DEV_AUTH_ENABLED=false` and `APP_ENV=production` in `.env`. The application startup lifecycle validates this configuration and refuses to start if `DEV_AUTH_ENABLED=true` in production.
2. **Rotate Secrets**:
   Generate a cryptographic 256-bit secret for `JWT_SECRET_KEY` (e.g., `openssl rand -hex 32`).
3. **Persistent LangGraph Checkpointer**:
   For multi-worker or containerized deployments (Kubernetes, ECS), change `CHECKPOINTER_TYPE=sqlite` or deploy a PostgreSQL-backed checkpointer (`AsyncPostgresSaver`) to share thread state across worker replicas.
4. **Connection Pool Tuning**:
   Tune `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` according to your expected concurrent request volume and MySQL connection limits.
5. **CORS Whitelisting**:
   Specify exact production domain origins in `CORS_ORIGINS` (e.g., `https://hotel.example.com`).

---

## 🔮 Future Extensions

The backend is cleanly structured to support future capabilities without modifying existing business logic:

- **Telephony & Real-time Voice (Twilio / WebRTC)**: Connect audio streams via WebSocket directly into the LangGraph state runner.
- **Payment Processing**: Integrate Stripe or payment terminal webhooks into the reservation confirmation lifecycle.
- **Housekeeping Push Notifications**: Dispatch real-time WebSocket events or SMS alerts to housekeeping staff upon room status updates.
- **Multi-Property Support**: Extend `HOTEL_INFO` and `ROOM` tables with `property_id` for multi-hotel chains.
