# 🏛️ Architecture, Workflows & System Mechanics Guide

This document provides a comprehensive diagrammatic and architectural walkthrough of the **Hotel Receptionist AI Agent Backend**. It illustrates the entire lifecycle of requests, the dual-path execution model (Direct REST vs. LangGraph Agent), safety guardrail evaluation, human-in-the-loop checkpoint interruptions, database concurrency controls, and state transitions.

---

## 📑 Table of Contents

1. [High-Level System Architecture](#1-high-level-system-architecture)
2. [Dual-Path Execution Model (Direct vs. Conversational)](#2-dual-path-execution-model-direct-vs-conversational)
3. [Conversational Agent Lifecycle & LangGraph Mechanics](#3-conversational-agent-lifecycle--langgraph-mechanics)
4. [Safety Classification & Human-in-the-Loop Approval Sequence](#4-safety-classification--human-in-the-loop-approval-sequence)
5. [Database Entity-Relationship Diagram (ERD)](#5-database-entity-relationship-diagram-erd)
6. [Booking & Room Lifecycle State Machines](#6-booking--room-lifecycle-state-machines)
7. [Concurrency, Idempotency & Optimistic Locking](#7-concurrency-idempotency--optimistic-locking)
8. [End-to-End Request Trace: Booking a Room](#8-end-to-end-request-trace-booking-a-room)

---

## 1. High-Level System Architecture

The system is strictly layered. Business logic, security, and persistence are 100% independent of the LLM:

```mermaid
graph TD
    subgraph ClientLayer ["1. Presentation / Client Layer"]
        User["Guest / Receptionist / Staff"]
        WebClient["Web UI / Mobile App / Swagger"]
        User --> WebClient
    end

    subgraph APILayer ["2. FastAPI Gateway & Security"]
        Router["FastAPI Router (/api/v1)"]
        AuthMiddleware["Security & Auth Middleware (JWT / Actor RBAC)"]
        Envelope["Response Envelope & Correlation ID (X-Request-ID)"]
        WebClient --> Router
        Router --> AuthMiddleware
        AuthMiddleware --> Envelope
    end

    subgraph AgenticCore ["3. LangGraph Agent & Safety Boundary"]
        LGState["LangGraph StateGraph"]
        LLM["Configured Model (Gemini 2.0 Flash / OpenAI GPT-4o)"]
        SafetyGate{"Safety Evaluator (Category A, B, C)"}
        CheckpointStore[("Checkpointer (Memory / SQLite)")]
        
        Envelope -->|Conversational Request| LGState
        LGState <--> CheckpointStore
        LGState <--> LLM
        LLM --> SafetyGate
    end

    subgraph ServiceLayer ["4. Deterministic Domain Services"]
        Tools["Agent Tools (tools.py)"]
        ResSvc["ReservationsService"]
        AvailSvc["AvailabilityService"]
        CheckInOutSvc["CheckInOutService"]
        HousekeepingSvc["HousekeepingService"]
        InfoSvc["HotelInfoService"]
        ReportSvc["ReportingService"]

        Envelope -->|Direct REST Request| ResSvc
        Envelope -->|Direct REST Request| AvailSvc
        Envelope -->|Direct REST Request| CheckInOutSvc

        SafetyGate -->|Approved Tool Execution| Tools
        Tools --> ResSvc
        Tools --> AvailSvc
        Tools --> CheckInOutSvc
        Tools --> HousekeepingSvc
        Tools --> InfoSvc
        Tools --> ReportSvc
    end

    subgraph PersistenceLayer ["5. Persistence & Database"]
        Repos["SQLAlchemy 2.0 Repositories"]
        ConnPool["Connection Pool (QueuePool)"]
        MySQLDB[("MySQL Database (hotel_hk)")]

        ResSvc --> Repos
        AvailSvc --> Repos
        CheckInOutSvc --> Repos
        HousekeepingSvc --> Repos
        InfoSvc --> Repos
        ReportSvc --> Repos

        Repos --> ConnPool
        ConnPool --> MySQLDB
    end
```

---

## 2. Dual-Path Execution Model (Direct vs. Conversational)

The architecture supports both standard REST APIs (for predictable web/mobile application buttons) and conversational agent endpoints (for natural language chat):

```mermaid
flowchart LR
    subgraph Inbound ["Client Requests"]
        ReqDirect["REST Endpoint: POST /api/v1/reservations"]
        ReqChat["Chat Endpoint: POST /api/v1/chat"]
    end

    subgraph Processing ["Application Processing"]
        Auth["Actor Verification & RBAC"]
        Agent["LangGraph Agent Reasoning & Tools"]
        Services["Deterministic Python Services"]
        DB[("MySQL Database")]
    end

    ReqDirect --> Auth
    ReqChat --> Auth

    Auth -->|Direct Route| Services
    Auth -->|Agent Route| Agent
    Agent -->|Tool Calls| Services

    Services --> DB
```

- **Direct Path**: Used for administrative screens, automated batch jobs, or high-throughput web forms where deterministic latency and direct responses are desired.
- **Conversational Path**: Used for guest self-service chats, telephone receptionists, and voice agents where the user speaks in natural language.

---

## 3. Conversational Agent Lifecycle & LangGraph Mechanics

Within `app/agent/graph.py`, each conversational turn executes as a stateful graph:

```mermaid
stateDiagram-v2
    [*] --> agent : Inbound User Message

    state agent {
        [*] --> FormatMessages : Inject System Prompt & Context
        FormatMessages --> CallLLM : Invoke Model with Bound Tools
        CallLLM --> CheckToolCalls : Examine Model Response
    }

    CheckToolCalls --> [*] : No Tool Calls (Direct Answer)
    CheckToolCalls --> should_continue : Tool Calls Requested

    state should_continue <<choice>>
    should_continue --> check_approval : Category C Tool (Needs Approval)
    should_continue --> execute_tools : Category A or B Tool (Auto-Execute)

    state check_approval {
        [*] --> CreateApprovalMetadata
        CreateApprovalMetadata --> Interrupt : Call interrupt(payload)
    }

    Interrupt --> [*] : Return pending_approval to Client

    state execute_tools {
        [*] --> SafeToolNode : Execute via Deterministic Service
        SafeToolNode --> FormatToolMessage : Create ToolMessage
    }

    execute_tools --> agent : Loop Back to LLM with Tool Output
```

### Graph Nodes Explained

1. **`agent`**: Formats the system prompt (incorporating current date, hotel policies, actor role, and conversation history) and invokes the chat model.
2. **`should_continue` conditional edge**:
   - If the model provided a text reply with no tool calls, route to `END`.
   - If the model proposed calling tools, inspect their **Safety Category**.
3. **`check_approval` (Human-in-the-Loop)**:
   - For sensitive tools (`create_reservation`, `cancel_reservation`, `check_in_guest`, `check_out_guest`), the node invokes LangGraph's `interrupt()`.
   - The thread execution is paused in the checkpointer, and a structured `pending_approval` envelope is returned to the user.
4. **`tools`**:
   - Auto-executes read-only or low-risk operational tools, feeds the structured result back as a `ToolMessage`, and loops back to `agent` to formulate a grounded response.

---

## 4. Safety Classification & Human-in-the-Loop Approval Sequence

This sequence diagram depicts how a guest requests a booking, how the system pauses for explicit confirmation, and how the approval resumes execution:

```mermaid
sequenceDiagram
    autonumber
    actor Guest as Guest (Client)
    participant API as FastAPI (/api/v1/chat)
    participant LG as LangGraph Workflow
    participant LLM as Model (Gemini/OpenAI)
    participant Svc as ReservationService
    participant DB as MySQL (hotel_hk)

    Guest->>API: "I want to book room 101 from Nov 1 to Nov 4"
    API->>LG: graph.invoke(messages, thread_id="t-123", actor=Guest)
    LG->>LLM: Model.invoke(messages, tools)
    LLM-->>LG: tool_call: create_reservation(room_id=1, check_in="2026-11-01", ...)
    
    rect rgb(255, 230, 200)
    Note over LG: Category C Tool Detected!
    LG->>LG: interrupt(pending_approval_dict)
    LG-->>API: Graph paused at checkpoint
    API-->>Guest: 200 OK {status: "PENDING_APPROVAL", pending_approval: {tool: "create_reservation", args: {...}}}
    end

    Note over Guest: Guest reviews dates, room details, and pricing quote

    Guest->>API: POST /api/v1/chat/approve {thread_id: "t-123", decision: "approve"}
    API->>LG: graph.invoke(Command(resume={"decision": "approve"}), thread_id="t-123")
    
    rect rgb(200, 240, 200)
    Note over LG: Resumed from Checkpoint!
    LG->>Svc: create_reservation(dto)
    Svc->>DB: Re-verify availability (SELECT FOR UPDATE)
    Svc->>DB: INSERT INTO BOOKING (BookingRef, CustomerId, RoomId, ...)
    DB-->>Svc: Commit successful
    Svc-->>LG: BookingConfirmedDTO (Ref: HK-202611-A8F2C)
    LG->>LLM: Formulate final confirmation message
    LLM-->>LG: "Your reservation is confirmed! Reference: HK-202611-A8F2C"
    LG-->>API: State updated
    API-->>Guest: 200 OK {response: "Your reservation is confirmed!...", status: "COMPLETED"}
    end
```

---

## 5. Database Entity-Relationship Diagram (ERD)

The database schema connects guest records, physical room inventory, bookings, housekeeping, and maintenance:

```mermaid
erDiagram
    CUSTOMER ||--o{ BOOKING : places
    ROOM_TYPE ||--|{ ROOM : categorizes
    ROOM ||--o{ BOOKING : assigned_to
    BOOKING ||--o{ PAYMENT : settles
    ROOM ||--o{ CLEANING_TASK : requires
    ROOM ||--o{ MAINTENANCE_REQUEST : reported_on
    STAFF ||--o{ CLEANING_TASK : assigned_to
    STAFF ||--o{ MAINTENANCE_REQUEST : reported_by

    CUSTOMER {
        int Customer_id PK
        varchar Name
        varchar Email
        varchar Phone UK
        varchar Gov_id
    }

    ROOM_TYPE {
        int Room_Type_id PK
        varchar Type_Name
        int Max_Occupancy
        decimal Base_Price
    }

    ROOM {
        int Room_id PK
        varchar Room_no UK
        int Room_Type_id FK
        enum Status "AVAILABLE, OCCUPIED, DIRTY, CLEANING, MAINTENANCE"
        decimal Price
    }

    BOOKING {
        int Booking_id PK
        varchar BookingRef UK "Extension: HK-YYYYMM-XXXXX"
        int Customer_id FK
        int Room_id FK
        date Check_in
        date Check_out
        enum Status "RESERVED, CHECKED_IN, CHECKED_OUT, CANCELLED, NO_SHOW"
        varchar IdempotencyKey UK "Extension: Unique UUID for retries"
        datetime CheckedIn_at "Extension"
        datetime CheckedOut_at "Extension"
        text Notes "Extension"
        int version "Extension: Optimistic locking counter"
    }

    PAYMENT {
        int Payment_id PK
        int Booking_id FK
        decimal Amount
        datetime Payment_date
        varchar Method
        enum Status "PENDING, COMPLETED, REFUNDED"
    }

    CLEANING_TASK {
        int Task_id PK
        int Room_id FK
        int Assigned_Staff_id FK
        date Scheduled_date
        enum Status "PENDING, IN_PROGRESS, COMPLETED"
    }

    MAINTENANCE_REQUEST {
        int Request_id PK
        int Room_id FK
        int Reported_by FK
        text Description
        enum Status "REPORTED, IN_PROGRESS, RESOLVED"
    }

    HOTEL_INFO {
        varchar config_key PK "Extension: Key-value FAQ store"
        text config_value
        varchar category
        varchar description
    }
```

---

## 6. Booking & Room Lifecycle State Machines

To preserve data integrity, all status transitions are strictly validated in Python domain rules before persisting to MySQL:

### Booking State Machine

```mermaid
stateDiagram-v2
    [*] --> RESERVED : create_reservation()
    
    RESERVED --> CHECKED_IN : check_in_guest() [Requires Check-In Date]
    RESERVED --> CANCELLED : cancel_reservation() [Refund Rule Applied]
    RESERVED --> NO_SHOW : audit_nightly_reconcile() [Late Arrival Expiry]
    
    CHECKED_IN --> CHECKED_OUT : check_out_guest() [Triggers Room DIRTY]
    
    CHECKED_OUT --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
```

### Room Physical State Machine

```mermaid
stateDiagram-v2
    [*] --> AVAILABLE
    
    AVAILABLE --> OCCUPIED : Guest Check-In
    OCCUPIED --> DIRTY : Guest Check-Out
    DIRTY --> CLEANING : Cleaning Task Assigned
    CLEANING --> AVAILABLE : Cleaning Task Completed
    
    AVAILABLE --> MAINTENANCE : Maintenance Issue Logged
    DIRTY --> MAINTENANCE : Major Repair Required
    MAINTENANCE --> DIRTY : Repair Resolved (Needs Clean)
    DIRTY --> AVAILABLE : Inspected & Cleaned
```

---

## 7. Concurrency, Idempotency & Optimistic Locking

In a production hotel environment, multiple guests or staff members may attempt to book the last available room simultaneously, or mobile apps may retry failed network connections. The backend handles this gracefully:

```mermaid
flowchart TD
    Req["Incoming Reservation Request"] --> IdemCheck{"Idempotency-Key Header Present?"}
    
    IdemCheck -->|Yes| QueryIdem["Query BOOKING by IdempotencyKey"]
    QueryIdem --> FoundExisting{"Booking Found?"}
    FoundExisting -->|Yes| ReturnExisting["Return 200 OK with Existing Booking (No Duplicate Write)"]
    FoundExisting -->|No| BeginTx["Begin Database Transaction"]
    
    IdemCheck -->|No| BeginTx
    
    BeginTx --> CheckInventory["Lock & Validate Room Availability [check_in, check_out)"]
    CheckInventory --> IsAvailable{"Room Available for Dates?"}
    
    IsAvailable -->|No| RollbackConf["Rollback & Raise 409 AvailabilityConflictError"]
    IsAvailable -->|Yes| InsertBooking["INSERT INTO BOOKING with version=1"]
    
    InsertBooking --> CommitTx{"Commit Transaction"}
    CommitTx -->|Success| ReturnCreated["Return 201 Created with BookingRef"]
    CommitTx -->|Unique Key or Lock Conflict| CatchConflict["Rollback & Translate to 409 Conflict"]
```

### Key Concurrency Invariants
1. **Half-Open Date Interval**: Check-in is inclusive, check-out is exclusive (`[check_in, check_out)`). A guest checking out on November 4 allows another guest to check in on November 4 without an inventory collision.
2. **Idempotency Key**: The client generates a unique key (UUID) per booking intent. If a network timeout occurs and the client retries, the server recognizes the key and returns the already-created booking instead of creating a second reservation.
3. **Optimistic Locking**: Every booking update verifies `WHERE version = :current_version`. If another process modified the booking concurrently, the transaction fails with `OptimisticLockError` and prompts a clean reload.

---

## 8. End-to-End Request Trace: Booking a Room

Here is the exact lifecycle of a guest request from HTTP request to database commit:

| Step | Component | Action |
| :---: | :--- | :--- |
| **1** | **FastAPI Router** | Receives `POST /api/v1/chat` with message: *"Book room 101 for Alice from Dec 10 to Dec 12"*. |
| **2** | **Security Layer** | Decodes JWT or Dev header into `Actor(actor_id="guest_1", role=ActorRole.GUEST)`. Attaches `request_id` to logger context. |
| **3** | **LangGraph Runner** | Loads the conversation thread from checkpointer. Appends user `HumanMessage`. |
| **4** | **Model Invocation** | Chat model inspects tools and selects `create_reservation(room_id=1, check_in="2026-12-10", check_out="2026-12-12")`. |
| **5** | **Safety Check** | `app/agent/graph.py` detects `create_reservation` is **Category C**. It triggers `interrupt()` with the pending booking parameters. |
| **6** | **Client Interruption** | FastAPI returns `200 OK` with `status: PENDING_APPROVAL` and the rate quote. |
| **7** | **Client Confirmation** | Guest confirms in the UI. Client sends `POST /api/v1/chat/approve` with `decision: "approve"`. |
| **8** | **LangGraph Resume** | Workflow resumes execution at the `tools` node. |
| **9** | **Deterministic Service** | `ReservationService.create_reservation()` revalidates dates, ensures room is not blocked, calculates rates, and generates booking reference `HK-202612-4B91A`. |
| **10** | **MySQL Persistence** | Inserts record into `BOOKING` table inside an atomic transaction. Database commits. |
| **11** | **Grounded Response** | Model receives the `ToolMessage` containing the confirmed booking data and outputs a polite confirmation to the guest. |
| **12** | **Client Response** | FastAPI returns the final `200 OK` response with the complete message history. |
