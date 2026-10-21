USE hotel_hk;

-- =========================================
-- Trigger 1: Prevent overlapping bookings on INSERT
-- =========================================
DROP TRIGGER IF EXISTS trg_booking_no_overlap_ins;

DELIMITER $$

CREATE TRIGGER trg_booking_no_overlap_ins
BEFORE INSERT ON BOOKING
FOR EACH ROW
BEGIN
  -- Only block overlap for active bookings
  IF NEW.Status IN ('RESERVED','CHECKED_IN') THEN
    IF EXISTS (
      SELECT 1
      FROM BOOKING b
      WHERE b.RoomId = NEW.RoomId
        AND b.Status IN ('RESERVED','CHECKED_IN')
        -- overlap if NOT (new ends before old starts OR new starts after old ends)
        AND NOT (NEW.CheckOut <= b.CheckIn OR NEW.CheckIn >= b.CheckOut)
    ) THEN
      SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Room already booked for selected dates';
    END IF;
  END IF;
END$$

DELIMITER ;

-- =========================================
-- Trigger 1b: Prevent overlapping bookings on UPDATE (change dates/room/status)
-- =========================================
DROP TRIGGER IF EXISTS trg_booking_no_overlap_upd;

DELIMITER $$

CREATE TRIGGER trg_booking_no_overlap_upd
BEFORE UPDATE ON BOOKING
FOR EACH ROW
BEGIN
  IF NEW.Status IN ('RESERVED','CHECKED_IN') THEN
    IF EXISTS (
      SELECT 1
      FROM BOOKING b
      WHERE b.RoomId = NEW.RoomId
        AND b.BookingId <> OLD.BookingId
        AND b.Status IN ('RESERVED','CHECKED_IN')
        AND NOT (NEW.CheckOut <= b.CheckIn OR NEW.CheckIn >= b.CheckOut)
    ) THEN
      SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Room already booked for selected dates (update)';
    END IF;
  END IF;
END$$

DELIMITER ;

-- =========================================
-- Trigger 2: When a booking is CHECKED_OUT -> mark room as DIRTY + create a cleaning task
-- =========================================
DROP TRIGGER IF EXISTS trg_booking_checkout_create_task;

DELIMITER $$

CREATE TRIGGER trg_booking_checkout_create_task
AFTER UPDATE ON BOOKING
FOR EACH ROW
BEGIN
  IF NEW.Status = 'CHECKED_OUT' AND OLD.Status <> 'CHECKED_OUT' THEN

    UPDATE ROOM
    SET Status = 'DIRTY'
    WHERE RoomId = NEW.RoomId;

    INSERT INTO CLEANING_TASK
      (RoomId, StaffId, TaskType, Status, Priority, Created_at, Note)
    VALUES
      (NEW.RoomId, NULL, 'TURNOVER', 'PENDING', 'HIGH', NOW(),
       CONCAT('Auto task from checkout, BookingId=', NEW.BookingId));

  END IF;
END$$

DELIMITER ;
