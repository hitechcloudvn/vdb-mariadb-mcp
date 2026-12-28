-- MariaDB Vector fixtures (11.8+).
USE shop;
CREATE TABLE documents (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(200) NOT NULL,
  embedding VECTOR(4) NOT NULL,
  VECTOR INDEX (embedding) M=8 DISTANCE=cosine
) ENGINE=InnoDB;
CREATE TABLE drafts (
  id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  embedding VECTOR(4) NOT NULL
) ENGINE=InnoDB;
INSERT INTO documents (title, embedding) VALUES
  ('phở', VEC_FromText('[0.1,0.2,0.3,0.4]')),
  ('pho', VEC_FromText('[0.4,0.3,0.2,0.1]'));
