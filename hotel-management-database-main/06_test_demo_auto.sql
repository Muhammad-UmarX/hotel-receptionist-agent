USE hotel_hk;

-- =========================================================
-- AUTO DEMO SCRIPT (no manual placeholders)
-- Safe to run top-to-bottom.
--
-- Auto selection rules:
-- - Customer: first CustomerId (ORDER BY CustomerId)
-- - Room:     first AVAILABLE room's RoomId, chosen by RoomNo order
--             (RoomId is selected; RoomNo is only used for sorting)
-- - Booking:  latest BookingId (ORDER BY BookingId DESC)
-- - Staff:    first active StaffId (ORDER BY StaffId)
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
-- 3) Show candidate customer + available rooms (transparency)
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
  (SELECT CustomerId FROM CUSTOMER ORDER BY CustomerId LIMIT 1),
  (SELECT RoomId FROM ROOM WHERE Status='AVAILABLE' ORDER BY RoomNo LIMIT 1),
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
-- Run manually by uncommenting:
-- =========================================================
/*
CALL sp_create_booking(
  (SELECT CustomerId FROM CUSTOMER ORDER BY CustomerId LIMIT 1),
  (SELECT RoomId FROM BOOKING ORDER BY BookingId DESC LIMIT 1),
  DATE_ADD(CURDATE(), INTERVAL 11 DAY),
  DATE_ADD(CURDATE(), INTERVAL 13 DAY)
);
*/

-- =========================================================
-- 6) Checkout (Procedure) -> Trigger automation
-- =========================================================
SELECT BookingId, RoomId, Status
FROM BOOKING
ORDER BY BookingId DESC
LIMIT 1;

CALL sp_checkout(
  (SELECT BookingId FROM BOOKING ORDER BY BookingId DESC LIMIT 1)
);

-- Verify room becomes DIRTY and task is created
SELECT RoomId, RoomNo, Status
FROM ROOM
WHERE RoomId = (SELECT RoomId FROM BOOKING ORDER BY BookingId DESC LIMIT 1);

SELECT *
FROM CLEANING_TASK
WHERE RoomId = (SELECT RoomId FROM BOOKING ORDER BY BookingId DESC LIMIT 1)
ORDER BY TaskId DESC
LIMIT 5;

-- =========================================================
-- 7) Assign staff to cleaning task
-- =========================================================
SELECT StaffId, FullName, Role
FROM STAFF
WHERE Is_active=1
ORDER BY StaffId
LIMIT 5;

UPDATE CLEANING_TASK
SET
  StaffId = (SELECT StaffId FROM STAFF WHERE Is_active=1 ORDER BY StaffId LIMIT 1),
  Status  = 'ASSIGNED'
WHERE TaskId = (
  SELECT TaskId FROM (
    SELECT TaskId
    FROM CLEANING_TASK
    WHERE RoomId = (SELECT RoomId FROM BOOKING ORDER BY BookingId DESC LIMIT 1)
    ORDER BY TaskId DESC
    LIMIT 1
  ) t
);


-- Verify
SELECT *
FROM CLEANING_TASK
WHERE TaskId = (
  SELECT TaskId FROM (
    SELECT TaskId
    FROM CLEANING_TASK
    WHERE RoomId = (SELECT RoomId FROM BOOKING ORDER BY BookingId DESC LIMIT 1)
    ORDER BY TaskId DESC
    LIMIT 1
  ) t
);

-- =========================================================
-- 8) Payment + Revenue view
-- Payment has UNIQUE(BookingId), so insert only if not exists.
-- =========================================================
INSERT INTO PAYMENT(BookingId, Amount, Method, Paid_at, Status)
SELECT
  b.BookingId, 2000.00, 'CARD', NOW(), 'PAID'
FROM (SELECT BookingId FROM BOOKING ORDER BY BookingId DESC LIMIT 1) b
WHERE NOT EXISTS (
  SELECT 1 FROM PAYMENT p WHERE p.BookingId = b.BookingId
);

SELECT * FROM PAYMENT ORDER BY PaymentId DESC LIMIT 5;
SELECT * FROM v_daily_revenue;

-- =========================================================
-- 9) Maintenance request (Optional)
-- =========================================================
INSERT INTO MAINTENANCE_REQUEST(RoomId, Status, Note)
VALUES (
  (SELECT RoomId FROM BOOKING ORDER BY BookingId DESC LIMIT 1),
  'OPEN',
  'Demo: AC not working'
);

SELECT * FROM MAINTENANCE_REQUEST ORDER BY RequestId DESC LIMIT 5;

-- =========================================================
-- 10) Show views
-- =========================================================
SELECT * FROM v_rooms_need_cleaning;
SELECT * FROM v_active_bookings;
SELECT * FROM v_today_inhouse;
