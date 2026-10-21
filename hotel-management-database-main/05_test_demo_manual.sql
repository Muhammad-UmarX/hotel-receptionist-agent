USE hotel_hk;
-- =========================================================
-- MANUAL DEMO SCRIPT (requires replacing placeholders)
-- How to use:
--   1) Run section 1-3 to SELECT the IDs
--   2) Replace:
--        X = CustomerId
--        Y = RoomId (Status='AVAILABLE')
--        Z = BookingId (latest booking)
--        S = StaffId (active)
--        T = TaskId (latest cleaning task)
--   3) Run each section step-by-step (do NOT run all at once)
-- Note:
--   - Section "Intentional FAIL" will raise an error (expected) and may stop execution.
-- =========================================================

SHOW TABLES;
SHOW TRIGGERS LIKE 'BOOKING';
SHOW PROCEDURE STATUS WHERE Db='hotel_hk';
SHOW FULL TABLES WHERE Table_type='VIEW';

-- =========================================================
-- 1) Quick "Show data" (prove DB is not empty)
-- =========================================================
SELECT COUNT(*) AS Customers FROM CUSTOMER;
SELECT COUNT(*) AS Rooms     FROM ROOM;
SELECT COUNT(*) AS Staffs    FROM STAFF;
SELECT COUNT(*) AS Bookings  FROM BOOKING;
SELECT COUNT(*) AS Payments  FROM PAYMENT;
SELECT COUNT(*) AS Tasks     FROM CLEANING_TASK;
SELECT COUNT(*) AS Maint     FROM MAINTENANCE_REQUEST;

-- =========================================================
-- 2) Show rooms
-- =========================================================
SELECT RoomId, RoomNo, RoomType, Status, BasePrice
FROM ROOM
ORDER BY RoomNo
LIMIT 20;

-- =========================================================
-- 3) Pick 1 CustomerId (X) + 1 AVAILABLE RoomId (Y) 
-- =========================================================
SELECT CustomerId, FullName, Phone
FROM CUSTOMER
ORDER BY CustomerId
LIMIT 5;

SELECT RoomId, RoomNo, Status
FROM ROOM
WHERE Status='AVAILABLE'
ORDER BY RoomNo
LIMIT 5;

-- =========================================================
-- 4) Create booking (Procedure) 
-- =========================================================
CALL sp_create_booking(
  X, Y,
  DATE_ADD(CURDATE(), INTERVAL 10 DAY),
  DATE_ADD(CURDATE(), INTERVAL 12 DAY)
);

-- Show newest bookings
SELECT BookingId, CustomerId, RoomId, CheckIn, CheckOut, Status
FROM BOOKING
ORDER BY BookingId DESC
LIMIT 5;

-- =========================================================
-- 5) Demonstrate anti-overlap trigger (intentional FAIL)
-- Expected: ERROR is thrown (overlap blocked)
-- =========================================================
CALL sp_create_booking(
  X, Y,
  DATE_ADD(CURDATE(), INTERVAL 11 DAY),
  DATE_ADD(CURDATE(), INTERVAL 13 DAY)
);

-- =========================================================
-- 6) Checkout (Procedure) -> Trigger automation 
-- =========================================================
SELECT BookingId, RoomId, Status
FROM BOOKING
ORDER BY BookingId DESC
LIMIT 1;

-- Checkout
CALL sp_checkout(Z);

-- Verify room becomes DIRTY and task is created
SELECT RoomId, RoomNo, Status
FROM ROOM
WHERE RoomId = Y;

SELECT *
FROM CLEANING_TASK
WHERE RoomId = Y
ORDER BY TaskId DESC;

-- =========================================================
-- 7) Assign staff to cleaning task 
-- =========================================================
SELECT StaffId, FullName, Role
FROM STAFF
WHERE Is_active=1
ORDER BY StaffId
LIMIT 5;

SELECT TaskId, RoomId, StaffId, Status, Priority, Created_at
FROM CLEANING_TASK
ORDER BY TaskId DESC
LIMIT 3;

-- Step C: assign staff and mark ASSIGNED
-- Replace S and T
UPDATE CLEANING_TASK
SET StaffId = S, Status='ASSIGNED'
WHERE TaskId = T;

-- Verify
SELECT * FROM CLEANING_TASK WHERE TaskId = T;

-- =========================================================
-- 8) Payment + Revenue view 
-- Payment has UNIQUE(BookingId), so only insert once per booking.
-- Replace Z = BookingId
-- =========================================================
INSERT INTO PAYMENT(BookingId, Amount, Method, Paid_at, Status)
VALUES (Z, 2000.00, 'CARD', NOW(), 'PAID');

SELECT * FROM PAYMENT ORDER BY PaymentId DESC LIMIT 5;
SELECT * FROM v_daily_revenue;

-- =========================================================
-- 9) Maintenance request (Optional)
-- Replace Y = RoomId
-- =========================================================
INSERT INTO MAINTENANCE_REQUEST(RoomId, Status, Note)
VALUES (Y, 'OPEN', 'Demo: AC not working');

SELECT * FROM MAINTENANCE_REQUEST ORDER BY RequestId DESC LIMIT 5;

-- =========================================================
-- 10) Show views 
-- =========================================================
SELECT * FROM v_rooms_need_cleaning;
SELECT * FROM v_active_bookings;
SELECT * FROM v_today_inhouse;
