-- Test fixtures for the integration tests (run as root on a throw-away server).
CREATE DATABASE IF NOT EXISTS shop CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE shop;
CREATE TABLE customers (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(190) NOT NULL,
  city VARCHAR(80) NOT NULL,
  UNIQUE KEY uk_email (email)
) ENGINE=InnoDB;
CREATE TABLE orders (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  customer_id INT UNSIGNED NOT NULL,
  status VARCHAR(20) NOT NULL,
  total DECIMAL(12,2) NOT NULL,
  created_at DATETIME NOT NULL,
  KEY idx_customer (customer_id),
  KEY idx_customer_created (customer_id, created_at),
  CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (id)
) ENGINE=InnoDB;
CREATE TABLE audit_events (
  happened_at DATETIME NOT NULL,
  message VARCHAR(255) NOT NULL
) ENGINE=InnoDB;
INSERT INTO customers (email, city)
  SELECT CONCAT('user', seq, '@example.test'), ELT(1 + seq % 3, 'Hà Nội', 'TP. Hồ Chí Minh', 'Đà Nẵng') FROM seq_1_to_500;
INSERT INTO orders (customer_id, status, total, created_at)
  SELECT 1 + seq % 500, ELT(1 + seq % 4, 'new', 'paid', 'shipped', 'cancelled'), seq % 997, '2026-01-01' + INTERVAL seq MINUTE
  FROM seq_1_to_5000;
INSERT INTO audit_events SELECT '2026-01-01' + INTERVAL seq SECOND, 'event' FROM seq_1_to_50;
ANALYZE TABLE customers, orders;

CREATE USER 'vdb_agent'@'%' IDENTIFIED BY 'ci-agent-pw' WITH MAX_USER_CONNECTIONS 5;
GRANT SELECT, SHOW VIEW ON shop.* TO 'vdb_agent'@'%';
GRANT SELECT ON performance_schema.* TO 'vdb_agent'@'%';
GRANT SLAVE MONITOR ON *.* TO 'vdb_agent'@'%';
CREATE USER 'vdb_writer'@'%' IDENTIFIED BY 'ci-writer-pw';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP ON shop.* TO 'vdb_writer'@'%';
