USE hotel_hk;

-- 1) View: Rooms that need cleaning (DIRTY, or with an unfinished cleaning task)
DROP VIEW IF EXISTS v_rooms_need_cleaning;

CREATE VIEW v_rooms_need_cleaning AS
SELECT
  r.RoomId,
  r.RoomNo,
  r.Status AS RoomStatus,
  ct.TaskId,
  ct.Status AS TaskStatus,
  ct.Priority,
  ct.Created_at AS TaskCreated_at,
  ct.Note
FROM ROOM r
LEFT JOIN CLEANING_TASK ct
  ON ct.RoomId = r.RoomId
 AND ct.Status IN ('PENDING','ASSIGNED','IN_PROGRESS')
WHERE r.Status IN ('DIRTY','CLEANING')
   OR ct.TaskId IS NOT NULL;

-- 2) View: Active bookings (RESERVED or CHECKED_IN)
DROP VIEW IF EXISTS v_active_bookings;

CREATE VIEW v_active_bookings AS
SELECT
  b.BookingId,
  b.Status AS BookingStatus,
  b.CheckIn,
  b.CheckOut,
  c.CustomerId,
  c.FullName,
  c.Phone,
  r.RoomId,
  r.RoomNo,
  r.RoomType,
  r.BasePrice
FROM BOOKING b
JOIN CUSTOMER c ON c.CustomerId = b.CustomerId
JOIN ROOM r     ON r.RoomId = b.RoomId
WHERE b.Status IN ('RESERVED','CHECKED_IN');

-- 3) View: Today's in-house bookings (guests staying today)
--    Condition: CheckIn <= TODAY < CheckOut, and not cancelled
DROP VIEW IF EXISTS v_today_inhouse;

CREATE VIEW v_today_inhouse AS
SELECT
  b.BookingId,
  b.Status AS BookingStatus,
  b.CheckIn,
  b.CheckOut,
  c.FullName,
  r.RoomNo,
  r.RoomType
FROM BOOKING b
JOIN CUSTOMER c ON c.CustomerId = b.CustomerId
JOIN ROOM r     ON r.RoomId = b.RoomId
WHERE b.Status <> 'CANCELLED'
  AND b.CheckIn <= CURDATE()
  AND CURDATE() < b.CheckOut;

-- 4) View: Daily revenue from payments
DROP VIEW IF EXISTS v_daily_revenue;

CREATE VIEW v_daily_revenue AS
SELECT
  DATE(p.Paid_at) AS PaidDate,
  COUNT(*) AS PaymentsCount,
  SUM(p.Amount) AS TotalAmount
FROM PAYMENT p
WHERE p.Status = 'PAID'
GROUP BY DATE(p.Paid_at)
ORDER BY PaidDate DESC;
