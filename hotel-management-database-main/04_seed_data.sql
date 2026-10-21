USE hotel_hk;
-- =========================================================
-- 04_seed_data.sql (no CTE)
-- 1) +20 rooms (501-520)
-- 2) +30 customers
-- 3) +100 bookings via procedure loop
-- =========================================================

-- -------------------------
-- 1) Add 30 customers
-- -------------------------
INSERT INTO CUSTOMER(FullName, Phone, Email) VALUES
('Alice Nguyen', '0900000001', 'alice@mail.com'),
('Bob Tran',    '0900000002', 'bob@mail.com'),
('Seed Customer 001','0901000001','seed001@mail.com'),
('Seed Customer 002','0901000002','seed002@mail.com'),
('Seed Customer 003','0901000003','seed003@mail.com'),
('Seed Customer 004','0901000004','seed004@mail.com'),
('Seed Customer 005','0901000005','seed005@mail.com'),
('Seed Customer 006','0901000006','seed006@mail.com'),
('Seed Customer 007','0901000007','seed007@mail.com'),
('Seed Customer 008','0901000008','seed008@mail.com'),
('Seed Customer 009','0901000009','seed009@mail.com'),
('Seed Customer 010','0901000010','seed010@mail.com'),
('Seed Customer 011','0901000011','seed011@mail.com'),
('Seed Customer 012','0901000012','seed012@mail.com'),
('Seed Customer 013','0901000013','seed013@mail.com'),
('Seed Customer 014','0901000014','seed014@mail.com'),
('Seed Customer 015','0901000015','seed015@mail.com'),
('Seed Customer 016','0901000016','seed016@mail.com'),
('Seed Customer 017','0901000017','seed017@mail.com'),
('Seed Customer 018','0901000018','seed018@mail.com'),
('Seed Customer 019','0901000019','seed019@mail.com'),
('Seed Customer 020','0901000020','seed020@mail.com'),
('Seed Customer 021','0901000021','seed021@mail.com'),
('Seed Customer 022','0901000022','seed022@mail.com'),
('Seed Customer 023','0901000023','seed023@mail.com'),
('Seed Customer 024','0901000024','seed024@mail.com'),
('Seed Customer 025','0901000025','seed025@mail.com'),
('Seed Customer 026','0901000026','seed026@mail.com'),
('Seed Customer 027','0901000027','seed027@mail.com'),
('Seed Customer 028','0901000028','seed028@mail.com'),
('Seed Customer 029','0901000029','seed029@mail.com'),
('Seed Customer 030','0901000030','seed030@mail.com');


-- -------------------------
-- 2) Add 20 rooms
-- -------------------------
INSERT INTO ROOM(RoomNo, RoomType, Capacity, BasePrice, Status) VALUES
('101', 'STANDARD', 2, 900.00,  'AVAILABLE'),
('102', 'DELUXE',   2, 1200.00, 'AVAILABLE'),
('201', 'SUITE',    4, 2500.00, 'AVAILABLE'),
('501','STANDARD',2,900.00,'AVAILABLE'),
('502','STANDARD',2,900.00,'AVAILABLE'),
('503','STANDARD',2,900.00,'AVAILABLE'),
('504','STANDARD',2,900.00,'AVAILABLE'),
('505','DELUXE',2,1200.00,'AVAILABLE'),
('506','DELUXE',2,1200.00,'AVAILABLE'),
('507','DELUXE',2,1200.00,'AVAILABLE'),
('508','SUITE',4,2500.00,'AVAILABLE'),
('509','SUITE',4,2500.00,'AVAILABLE'),
('510','STANDARD',2,900.00,'AVAILABLE'),
('511','STANDARD',2,900.00,'AVAILABLE'),
('512','STANDARD',2,900.00,'AVAILABLE'),
('513','STANDARD',2,900.00,'AVAILABLE'),
('514','STANDARD',2,900.00,'AVAILABLE'),
('515','DELUXE',2,1200.00,'AVAILABLE'),
('516','DELUXE',2,1200.00,'AVAILABLE'),
('517','DELUXE',2,1200.00,'AVAILABLE'),
('518','SUITE',4,2500.00,'AVAILABLE'),
('519','SUITE',4,2500.00,'AVAILABLE'),
('520','STANDARD',2,900.00,'AVAILABLE');

-- Staff
INSERT INTO STAFF(FullName, Phone, Role, Is_active)
VALUES ('Linh Housekeeper', '0900000100', 'HOUSEKEEPING', TRUE);

INSERT INTO STAFF(FullName, Phone, Role, Is_active)
VALUES ('Jayden Housekeeper', '0900000111', 'HOUSEKEEPING', TRUE);

-- -------------------------
-- 3) Create 100 bookings via procedure loop
-- -------------------------
DROP PROCEDURE IF EXISTS sp_seed_100_bookings;
DELIMITER $$

CREATE PROCEDURE sp_seed_100_bookings()
BEGIN
  DECLARE k INT DEFAULT 0;
  DECLARE room_cnt INT;
  DECLARE cust_cnt INT;
  DECLARE pick_room_rn INT;
  DECLARE pick_cust_rn INT;
  DECLARE picked_room_id BIGINT UNSIGNED;
  DECLARE picked_cust_id BIGINT UNSIGNED;

  DROP TEMPORARY TABLE IF EXISTS tmp_rooms;
  DROP TEMPORARY TABLE IF EXISTS tmp_customers;

  CREATE TEMPORARY TABLE tmp_rooms (
    rn INT PRIMARY KEY,
    RoomId BIGINT UNSIGNED NOT NULL
  ) ENGINE=MEMORY;

  CREATE TEMPORARY TABLE tmp_customers (
    rn INT PRIMARY KEY,
    CustomerId BIGINT UNSIGNED NOT NULL
  ) ENGINE=MEMORY;

  SET @r := 0;
  INSERT INTO tmp_rooms (rn, RoomId)
  SELECT (@r := @r + 1) AS rn, RoomId
  FROM ROOM
  ORDER BY RoomId;

  SET @c := 0;
  INSERT INTO tmp_customers (rn, CustomerId)
  SELECT (@c := @c + 1) AS rn, CustomerId
  FROM CUSTOMER
  ORDER BY CustomerId;

  SELECT COUNT(*) INTO room_cnt FROM tmp_rooms;
  SELECT COUNT(*) INTO cust_cnt FROM tmp_customers;

  WHILE k < 100 DO
    SET pick_room_rn = (k MOD room_cnt) + 1;
    SET pick_cust_rn = (k MOD cust_cnt) + 1;

    SELECT RoomId INTO picked_room_id
    FROM tmp_rooms
    WHERE rn = pick_room_rn;

    SELECT CustomerId INTO picked_cust_id
    FROM tmp_customers
    WHERE rn = pick_cust_rn;

    CALL sp_create_booking(
      picked_cust_id,
      picked_room_id,
      DATE_ADD(CURDATE(), INTERVAL k DAY),
      DATE_ADD(CURDATE(), INTERVAL k + 1 DAY)
    );

    SET k = k + 1;
  END WHILE;
END$$

DELIMITER ;

CALL sp_seed_100_bookings();
DROP PROCEDURE IF EXISTS sp_seed_100_bookings;

-- -------------------------
-- Verify
-- -------------------------
SELECT COUNT(*) AS TotalRooms FROM ROOM;
SELECT COUNT(*) AS TotalCustomers FROM CUSTOMER;
SELECT COUNT(*) AS TotalBookings FROM BOOKING;

SELECT BookingId, CustomerId, RoomId, CheckIn, CheckOut, Status
FROM BOOKING
ORDER BY BookingId DESC
LIMIT 10;

SELECT COUNT(*) FROM BOOKING;
