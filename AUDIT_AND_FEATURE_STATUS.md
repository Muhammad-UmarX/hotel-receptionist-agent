# Hotel Receptionist Agent — Feature Audit & Implementation Status

Audit of the 108 requirements in `Functions (2).docx` against the existing codebase (`app/db/models`, `app/db/repositories`, `app/services`, `app/agent`, `app/api`) and the live MySQL schema (`ROOM`, `CUSTOMER`, `BOOKING`, `PAYMENT`, `STAFF`, `CLEANING_TASK`, `MAINTENANCE_REQUEST`, `HOTEL_INFO`).

> **Scope Principle**: Only capabilities supported by the existing MySQL schema and appropriate for the Hotel Receptionist Agent are implemented. Features requiring new database tables or columns are explicitly marked `BLOCKED` (schema extension required) rather than forced or fabricated.

---

## 1. Guest-Facing Information (G01–G15)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **G01** | List available room types and descriptions | PARTIALLY IMPLEMENTED | `list_rooms` (`RoomManagementService`) | No category summary tool (`list_room_types`) grouping types, capacities, and price ranges |
| **G02** | Retrieve room prices and rates | IMPLEMENTED | `search_room_availability`, `list_rooms` | Category-level rate summary via `list_room_types` |
| **G03** | Search rooms by bed type and configuration | BLOCKED | None | `ROOM` table has no `BedType` / configuration column |
| **G04** | Retrieve hotel facilities and amenities | PARTIALLY IMPLEMENTED | `HotelInfoService.get_amenities()`, `get_hotel_faq` | `get_hotel_amenities` not exposed as a dedicated agent tool |
| **G05** | Retrieve breakfast and meal package information | PARTIALLY IMPLEMENTED | `get_hotel_faq(topic="dining")` | `HOTEL_INFO` stores restaurant hours; no separate meal package pricing table |
| **G06** | Provide check-in and check-out policies | IMPLEMENTED | `get_hotel_policies`, `get_hotel_faq` | None |
| **G07** | Retrieve airport pickup and transportation services | BLOCKED | None | Not present in `HOTEL_INFO` seed data or any transport table |
| **G08** | Retrieve parking availability and information | IMPLEMENTED | `get_hotel_faq(topic="parking")`, `HotelInfoService.get_amenities()` | None |
| **G09** | Handle extra bed requests and pricing | BLOCKED | None | No extra-bed pricing/inventory schema |
| **G10** | Retrieve pet policies | IMPLEMENTED | `get_hotel_policies`, `get_hotel_faq(topic="pets")` | None |
| **G11** | Retrieve reservation cancellation policies | IMPLEMENTED | `get_hotel_policies`, `get_hotel_faq(topic="cancel")` | None |
| **G12** | Handle early check-in requests | PARTIALLY IMPLEMENTED | `get_hotel_policies`, `create_reservation(notes=...)`, `modify_reservation(notes=...)` | Handled via policy check + booking notes |
| **G13** | Handle late check-out requests | PARTIALLY IMPLEMENTED | `get_hotel_policies`, `modify_reservation(notes=...)` | Handled via policy check + booking notes |
| **G14** | Provide hotel address and directions | IMPLEMENTED | `get_hotel_profile`, `get_hotel_faq(topic="address")` | None |
| **G15** | Retrieve restaurant information and operating hours | IMPLEMENTED | `get_hotel_faq(topic="restaurant")`, `HotelInfoService.get_amenities()` | None |

---

## 2. Room Availability and Reservations (R01–R18)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **R01** | Check room availability for specified dates | IMPLEMENTED | `search_room_availability`, `AvailabilityService.check_room_available()` | None |
| **R02** | Search rooms based on guest count and required room quantity | PARTIALLY IMPLEMENTED | `search_room_availability(guest_count=...)` | Supports `guest_count`; multi-room bundle booking is out of single-booking schema scope |
| **R03** | List available room categories | PARTIALLY IMPLEMENTED | `search_room_availability` | Dedicated `list_room_types` summary tool |
| **R04** | Find the cheapest available room | MISSING | None | `AvailabilityService.find_cheapest_available_room()` + agent tool |
| **R05** | Filter available rooms by amenities | BLOCKED | None | `ROOM` table has no per-room `Amenities` column |
| **R06** | Calculate estimated reservation costs for multiple nights | IMPLEMENTED | `search_room_availability` (`calculate_booking_price`) | None |
| **R07** | Create a reservation | IMPLEMENTED | `create_reservation` (`ReservationService.create_reservation`) | None |
| **R08** | Retrieve an existing reservation | IMPLEMENTED | `get_reservation_details` | None |
| **R09** | Search reservations by guest name or identifying info | MISSING | `get_reservation_details` (ID/ref only) | `ReservationService.search_reservations(query=...)` + agent tool |
| **R10** | Modify reservation check-in and check-out dates | IMPLEMENTED | `modify_reservation` | None |
| **R11** | Extend an existing reservation after checking availability | IMPLEMENTED | `modify_reservation(booking_id, check_out=...)` | Works for both `RESERVED` and `CHECKED_IN` bookings |
| **R12** | Cancel an existing reservation | IMPLEMENTED | `cancel_reservation` | None |
| **R13** | Change the room category of an existing reservation | PARTIALLY IMPLEMENTED | `modify_reservation(booking_id, room_id=...)` | Requires passing target `room_id` after searching availability |
| **R14** | Retrieve the total number of booked rooms | PARTIALLY IMPLEMENTED | `get_operational_summary` | Occupied/active counts in summary |
| **R15** | Retrieve today's upcoming reservations and arrivals | IMPLEMENTED | `get_daily_arrivals` | None |
| **R16** | Retrieve currently unoccupied rooms | IMPLEMENTED | `list_rooms(status="AVAILABLE")` | None |
| **R17** | Retrieve reservations within a specified date range | PARTIALLY IMPLEMENTED | `ReservationService.list_reservations(start_date, end_date)` | Not exposed as an agent tool (`list_reservations_by_date_range`) |
| **R18** | Calculate total reservation costs including additional charges | BLOCKED | `calculate_booking_price` (room + tax only) | No additional-charges / folio line-items table in schema |

---

## 3. Guest and Customer Management (C01–C10)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **C01** | Register a new guest | IMPLEMENTED | `create_or_get_guest` | None |
| **C02** | Search guest records using phone or other identifying info | PARTIALLY IMPLEMENTED | `get_guest_profile` (phone/ID), `GuestService.search_guests()` | `search_guests` by name not exposed as an agent tool |
| **C03** | Retrieve guest booking history | IMPLEMENTED | `list_guest_reservations` | None |
| **C04** | Update guest phone numbers | PARTIALLY IMPLEMENTED | `GuestService.update_guest()` | Not exposed as an agent tool (`update_guest_profile`) |
| **C05** | Update guest email addresses | PARTIALLY IMPLEMENTED | `GuestService.update_guest()` | Not exposed as an agent tool (`update_guest_profile`) |
| **C06** | Calculate the number of previous stays for a guest | MISSING | `list_guest_reservations` | Completed stay count in guest booking history / summary |
| **C07** | Retrieve all currently checked-in guests | MISSING | `BookingRepository.list_by_status(CHECKED_IN)` | Not exposed as an agent tool (`list_checked_in_guests`) |
| **C08** | Identify guests who have not checked out | PARTIALLY IMPLEMENTED | `get_overdue_checkouts` | Combined with `list_checked_in_guests` |
| **C09** | Retrieve today's arriving guests | IMPLEMENTED | `get_daily_arrivals` | None |
| **C10** | Retrieve today's departing guests | IMPLEMENTED | `get_daily_departures` | None |

---

## 4. Check-in and Check-out Management (CI01–CI10)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **CI01** | Check in a guest | IMPLEMENTED | `check_in_guest` | None |
| **CI02** | Validate reservation eligibility for check-in | PARTIALLY IMPLEMENTED | `assert_checkin_eligible` (internal rule) | Read-only `check_checkin_eligibility` helper & tool |
| **CI03** | Retrieve rooms ready for check-in | IMPLEMENTED | `list_rooms(status="AVAILABLE")` | None |
| **CI04** | Retrieve currently checked-in guests | MISSING | `BookingRepository.list_by_status(CHECKED_IN)` | Expose `list_checked_in_guests` tool |
| **CI05** | Process guest check-out | IMPLEMENTED | `check_out_guest` | None |
| **CI06** | Retrieve room checkout and occupancy status | IMPLEMENTED | `list_rooms`, `get_operational_summary` | Dedicated `get_room_details` tool for single-room lookup |
| **CI07** | Retrieve guests expected to check out today | IMPLEMENTED | `get_daily_departures` | None |
| **CI08** | Extend a guest's stay after checking availability | IMPLEMENTED | `modify_reservation` | Already validates conflicts for `CHECKED_IN` bookings |
| **CI09** | Check whether a particular room is occupied | PARTIALLY IMPLEMENTED | `RoomManagementService.get_room_by_number()` | Expose `get_room_details` tool (by room number or ID) |
| **CI10** | Identify overdue check-outs | IMPLEMENTED | `get_overdue_checkouts` | None |

---

## 5. Billing and Payment Management (P01–P12)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **P01** | Retrieve a guest's outstanding balance | MISSING | `Payment` ORM model exists | `PaymentRepository`, `PaymentService`, `get_booking_billing_summary` tool |
| **P02** | Generate a billing summary for a room/booking | MISSING | `Payment` ORM model exists | `PaymentService.get_billing_summary()` + agent tool |
| **P03** | Calculate total amount owed by a guest | MISSING | `Payment` ORM model exists | `PaymentService.get_guest_outstanding_balance()` + agent tool |
| **P04** | Retrieve reservation payment status | MISSING | `Payment` ORM model exists | Included in `get_booking_billing_summary` |
| **P05** | Record a cash or other authorized payment | MISSING | `Payment` ORM model exists | `PaymentService.record_payment()` + Category C agent tool |
| **P06** | Retrieve payments received within a date range | MISSING | `Payment` ORM model exists | `PaymentRepository.list_by_date_range()` + `PaymentService` + tool |
| **P07** | Generate guest invoices | PARTIALLY IMPLEMENTED | None | Structured billing summary DTO covers itemized stay + tax + payment status (PDF generation out of scope) |
| **P08** | Retrieve reservations with outstanding payments | MISSING | `Payment` ORM model exists | `PaymentService.list_unpaid_bookings()` + agent tool |
| **P09** | Retrieve accepted payment methods | MISSING | `PaymentMethod` enum (`CASH`, `CARD`, `TRANSFER`) | Exposed via `get_accepted_payment_methods` / `HotelInfoService` |
| **P10** | Process or initiate payment refunds | MISSING | `PaymentStatus.REFUNDED` enum exists | `PaymentService.refund_payment()` + Category C agent tool |
| **P11** | Calculate total hotel revenue for a period | MISSING | `Payment` ORM model exists | `ReportingService.get_revenue_report()` + agent tool |
| **P12** | Generate revenue breakdowns by source/category | PARTIALLY IMPLEMENTED | `Payment` + `Room.RoomType` | Revenue breakdown by room category & payment method in `get_revenue_report` |

---

## 6. Hotel Services and Guest Requests (S01–S10)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **S01** | Create room-service requests | BLOCKED | None | No `ROOM_SERVICE_ORDER` / menu table in schema |
| **S02** | Create housekeeping requests | IMPLEMENTED | `create_cleaning_task` | None |
| **S03** | Handle fresh towel requests | PARTIALLY IMPLEMENTED | `create_cleaning_task(task_type="DAILY", notes="Fresh towels")` | No dedicated guest-request table; supported via housekeeping task notes |
| **S04** | Create maintenance requests for faulty equipment | IMPLEMENTED | `create_maintenance_request` | None |
| **S05** | Schedule room cleaning | IMPLEMENTED | `create_cleaning_task` | None |
| **S06** | Handle additional amenity requests (pillows, etc.) | PARTIALLY IMPLEMENTED | `create_cleaning_task(notes=...)` | No dedicated amenity-request table; supported via housekeeping task notes |
| **S07** | Retrieve status of guest service requests | PARTIALLY IMPLEMENTED | `HousekeepingService.list_room_cleaning_tasks()`, `list_room_maintenance_requests()` | Expose room task/request status lookup tool |
| **S08** | Cancel existing service requests | PARTIALLY IMPLEMENTED | `HousekeepingService.update_cleaning_task(status=CANCELLED)`, `update_maintenance_request(status=CANCELLED)` | Expose `update_cleaning_task` and `update_maintenance_request` tools |
| **S09** | Retrieve restaurant operating hours | IMPLEMENTED | `get_hotel_faq(topic="restaurant")` | None |
| **S10** | Create luggage assistance requests | BLOCKED | None | No bellhop/concierge request table in schema |

---

## 7. Housekeeping and Room Management (H01–H10)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **H01** | Retrieve rooms requiring cleaning | IMPLEMENTED | `list_rooms(status="DIRTY")` | None |
| **H02** | Retrieve clean and ready rooms | IMPLEMENTED | `list_rooms(status="AVAILABLE")` | None |
| **H03** | Update a room's housekeeping status to cleaned | IMPLEMENTED | `update_room_status`, `HousekeepingService.update_cleaning_task(status=DONE)` | Expose `update_cleaning_task` tool |
| **H04** | Assign housekeeping tasks to employees | PARTIALLY IMPLEMENTED | `HousekeepingService.update_cleaning_task(staff_id=...)` | Expose `update_cleaning_task` tool + `StaffRepository` validation |
| **H05** | Retrieve pending housekeeping tasks | PARTIALLY IMPLEMENTED | `HousekeepingService.list_pending_cleaning_tasks()` | Expose `list_pending_cleaning_tasks` tool |
| **H06** | Retrieve rooms currently under maintenance | IMPLEMENTED | `list_rooms(status="MAINTENANCE")` | None |
| **H07** | Mark rooms as unavailable | IMPLEMENTED | `update_room_status(new_status="MAINTENANCE")` | None |
| **H08** | Create maintenance records for faulty rooms | IMPLEMENTED | `create_maintenance_request` | None |
| **H09** | Retrieve pending maintenance requests | PARTIALLY IMPLEMENTED | `HousekeepingService.list_open_maintenance_requests()` | Expose `list_open_maintenance_requests` tool |
| **H10** | Retrieve room cleaning history within a period | PARTIALLY IMPLEMENTED | `CleaningTaskRepository.list_by_room()` | Expose room cleaning history lookup |

---

## 8. Management and Administrative Reporting (M01–M15)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **M01** | Retrieve current number of occupied rooms | IMPLEMENTED | `get_operational_summary` | None |
| **M02** | Calculate current hotel occupancy rate | PARTIALLY IMPLEMENTED | `get_operational_summary` (raw counts) | Add explicit `occupancy_rate_percent` in summary/report |
| **M03** | Retrieve total number of available rooms | IMPLEMENTED | `get_operational_summary` | None |
| **M04** | Generate daily revenue reports | MISSING | None | `ReportingService.get_revenue_report(start_date, end_date)` + tool |
| **M05** | Generate monthly revenue reports | MISSING | None | Covered by `get_revenue_report(start_date, end_date)` |
| **M06** | Retrieve number of reservations in a period | MISSING | `BookingRepository.list_by_date_range()` | Included in `get_revenue_report` & `list_reservations_by_date_range` |
| **M07** | Retrieve reservation cancellation statistics | MISSING | None | Cancellation count & rate in `get_revenue_report` |
| **M08** | Generate daily check-in and check-out reports | IMPLEMENTED | `get_operational_summary`, `get_daily_arrivals`, `get_daily_departures` | None |
| **M09** | Identify room category generating the most revenue | MISSING | None | Revenue by `RoomType` in `get_revenue_report` |
| **M10** | Analyze room occupancy and utilization | PARTIALLY IMPLEMENTED | `get_operational_summary` | Enhanced with occupancy rate & average stay duration |
| **M11** | Retrieve outstanding payment reports | MISSING | None | `list_unpaid_bookings` via `PaymentService` |
| **M12** | Retrieve total number of currently staying guests | PARTIALLY IMPLEMENTED | `BookingRepository.list_by_status(CHECKED_IN)` | Exposed via `list_checked_in_guests` |
| **M13** | Compare revenue between different periods | PARTIALLY IMPLEMENTED | None | Caller/agent can invoke `get_revenue_report` for two date ranges |
| **M14** | Calculate average guest stay duration | MISSING | None | Computed in `get_revenue_report` |
| **M15** | Identify busiest booking dates | PARTIALLY IMPLEMENTED | None | Top booking dates computed in `get_revenue_report` |

---

## 9. Staff and Operational Management (ST01–ST08)

| Feature ID | Feature Name | Status | Existing Function/Tool | Missing Components |
| :--- | :--- | :--- | :--- | :--- |
| **ST01** | Retrieve all hotel employee records | MISSING | `Staff` ORM model exists | `StaffRepository`, `StaffService`, `list_staff` tool |
| **ST02** | Retrieve employees by department/role | MISSING | `Staff.Role` (`HOUSEKEEPING`, `SUPERVISOR`, `FRONTDESK`) | `list_staff(role=...)` tool |
| **ST03** | Assign maintenance tasks to employees | BLOCKED | `MAINTENANCE_REQUEST` table | `MAINTENANCE_REQUEST` has no `StaffId` FK column |
| **ST04** | Retrieve pending tasks assigned to an employee | PARTIALLY IMPLEMENTED | `CleaningTaskRepository.list_by_staff()` | Expose `list_staff_tasks` tool via `StaffService` |
| **ST05** | Retrieve employee assignments for specific rooms | PARTIALLY IMPLEMENTED | `CleaningTaskRepository.list_by_room()` | Cleaning tasks include `staff_id` |
| **ST06** | Retrieve completed maintenance tasks in a period | BLOCKED | `MAINTENANCE_REQUEST` table | `MAINTENANCE_REQUEST` has no `Done_at` completion timestamp column |
| **ST07** | Retrieve employees currently on duty | BLOCKED | `Staff.Is_active` (active flag only) | No shift/attendance schedule table in schema |
| **ST08** | Generate employee task completion statistics | PARTIALLY IMPLEMENTED | `CleaningTask` has `StaffId`, `Status` | Computable for housekeeping tasks via `StaffService` |

---

## 10. Architectural Findings & Prioritized Implementation Plan

### Duplicate / Overlapping Tools Identified
- `get_hotel_faq`, `get_hotel_profile`, `get_hotel_policies` overlap slightly on check-in/out/address info, but each serves a distinct purpose (natural-language FAQ vs structured profile DTO vs structured policy DTO) — keep all three and add `get_hotel_amenities`.
- `RoomManagementService.get_room_by_number()` and `AvailabilityService.get_room_by_number()` duplicate single-room lookup; keep `RoomManagementService` as the canonical source for the `get_room_details` tool.

### Schema-Blocked Features (Deferred — Do Not Force)
- `G03` (bed types), `G07` (airport pickup), `G09` (extra bed pricing), `R05` (per-room amenities), `R18` (extra folio charges), `S01` (room service orders), `S10` (luggage requests), `ST03`/`ST06` (maintenance staff assignment & completion timestamp), `ST07` (shift duty roster).

### Security & LangGraph Workflow Improvements
- **Deterministic RBAC enforcement in `app/agent/graph.py`**: Previously, `execute_tools` did not enforce role restrictions — a `GUEST` actor could theoretically trigger staff-only tools if the LLM emitted them. We will add `STAFF_ONLY_TOOLS` enforcement directly in `execute_tools` so guests receive an `AUTHORIZATION_DENIED` tool error for front-desk/manager/staff tools.
- **Category C human approval expansion**: Add `record_payment`, `refund_payment`, `update_cleaning_task`, and `update_maintenance_request` to `CATEGORY_C_TOOLS`.

### Implementation Scope (Incremental, Zero Schema Changes) — COMPLETED
1. **Local Ollama LLM Module (`app/agent/local_model.py`)**: Configured `qwen3.5:4b` via `langchain-ollama` (`ChatOllama`) with `MODEL_PROVIDER=ollama`, keeping cloud providers (`google_gemini`, `openai`) intact.
2. **Billing & Payment Layer (`app/db/repositories/payment.py`, `app/services/payments.py`, `app/schemas/payment.py`)**: Implemented `P01`, `P02`, `P03`, `P04`, `P05`, `P06`, `P08`, `P09`, `P10`, `P11`, `P12`, `M11`.
3. **Staff Layer (`app/db/repositories/staff.py`, `app/services/staff.py`, `app/schemas/operations.py`)**: Implemented `ST01`, `ST02`, `ST04`, `ST08`.
4. **Service Enhancements**:
   - `AvailabilityService.find_cheapest_available_room()` (`R04`) & `list_room_types()` (`G01`, `G02`, `R03`).
   - `ReservationService.search_reservations()` (`R09`), `list_checked_in_bookings()` (`C07`, `C08`, `CI04`, `M12`), and `get_guest_stay_summary()` (`C06`).
   - `CheckInOutService.check_checkin_eligibility()` (`CI02`).
   - `ReportingService.get_revenue_and_booking_report()` (`M04`, `M05`, `M06`, `M07`, `M09`, `M13`, `M14`, `M15`).
5. **Agent Tools & Deterministic RBAC (`app/agent/tools.py`, `app/agent/graph.py`)**: Exposed all 25 newly implemented/previously unexposed in-scope tools (46 total domain tools) with Pydantic validation, Category C human-approval checkpoints, and deterministic `STAFF_ONLY_TOOLS` enforcement for `GUEST` actors.
6. **Automated Tests (`tests/unit/test_local_llm_and_extended_tools.py`)**: Added 18 new unit tests; 200 / 200 unit tests passing, `ruff check` passing, and `mypy` clean on all new/modified modules.
