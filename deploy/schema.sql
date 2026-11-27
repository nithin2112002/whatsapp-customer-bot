-- MySQL 8 schema. The app creates these automatically when AUTO_CREATE_TABLES=true;
-- use this file if you prefer to manage the database yourself. models.py is the source of truth.
CREATE DATABASE IF NOT EXISTS whatsapp_bot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE whatsapp_bot;

CREATE TABLE IF NOT EXISTS accounts (
  id INT AUTO_INCREMENT PRIMARY KEY,
  email VARCHAR(254) NOT NULL UNIQUE,
  password_hash VARCHAR(200) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS businesses (
  id INT AUTO_INCREMENT PRIMARY KEY,
  slug VARCHAR(64) NOT NULL UNIQUE,
  name VARCHAR(120) NOT NULL,
  category VARCHAR(40) NOT NULL,
  whatsapp_number VARCHAR(40) NULL UNIQUE,
  account_id INT NULL,
  public_demo TINYINT(1) NOT NULL DEFAULT 0,
  twilio_account_sid VARCHAR(64) NULL,
  twilio_auth_token_enc VARCHAR(300) NULL,
  persona TEXT NOT NULL,
  greeting TEXT NOT NULL,
  currency VARCHAR(8) NOT NULL DEFAULT 'INR',
  required_lead_fields JSON NOT NULL,
  lead_hints JSON NOT NULL,
  crm_webhook_url VARCHAR(500) NULL,
  staff_whatsapp VARCHAR(40) NULL,
  active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX ix_businesses_account_id (account_id),
  CONSTRAINT fk_businesses_account FOREIGN KEY (account_id) REFERENCES accounts(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS faqs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  business_id INT NOT NULL,
  question TEXT NOT NULL,
  answer TEXT NOT NULL,
  keywords VARCHAR(255) NOT NULL DEFAULT '',
  INDEX ix_faqs_business_id (business_id),
  CONSTRAINT fk_faqs_business FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS products (
  id INT AUTO_INCREMENT PRIMARY KEY,
  business_id INT NOT NULL,
  name VARCHAR(160) NOT NULL,
  description TEXT NOT NULL,
  category VARCHAR(60) NOT NULL DEFAULT '',
  tags VARCHAR(255) NOT NULL DEFAULT '',
  price DECIMAL(14,2) NULL,
  url VARCHAR(500) NULL,
  available TINYINT(1) NOT NULL DEFAULT 1,
  INDEX ix_products_business_id (business_id),
  CONSTRAINT fk_products_business FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS customers (
  id INT AUTO_INCREMENT PRIMARY KEY,
  business_id INT NOT NULL,
  phone VARCHAR(40) NOT NULL,
  profile_name VARCHAR(120) NULL,
  handoff TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_customer_business_phone (business_id, phone),
  INDEX ix_customers_business_id (business_id),
  CONSTRAINT fk_customers_business FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS messages (
  id INT AUTO_INCREMENT PRIMARY KEY,
  customer_id INT NOT NULL,
  role VARCHAR(12) NOT NULL,
  content TEXT NOT NULL,
  twilio_sid VARCHAR(64) NULL UNIQUE,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX ix_messages_customer_id_id (customer_id, id),
  CONSTRAINT fk_messages_customer FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS leads (
  id INT AUTO_INCREMENT PRIMARY KEY,
  business_id INT NOT NULL,
  customer_id INT NOT NULL,
  name VARCHAR(120) NULL,
  phone VARCHAR(40) NOT NULL,
  email VARCHAR(254) NULL,
  interest VARCHAR(255) NULL,
  budget VARCHAR(120) NULL,
  timeline VARCHAR(120) NULL,
  location VARCHAR(160) NULL,
  notes TEXT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'collecting',
  crm_status VARCHAR(12) NOT NULL DEFAULT 'pending',
  crm_external_id VARCHAR(64) NULL,
  crm_error VARCHAR(500) NULL,
  crm_synced_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  qualified_at DATETIME NULL,
  INDEX ix_leads_business_id (business_id),
  INDEX ix_leads_status (status),
  INDEX ix_leads_customer_status (customer_id, status),
  CONSTRAINT fk_leads_business FOREIGN KEY (business_id) REFERENCES businesses(id) ON DELETE CASCADE,
  CONSTRAINT fk_leads_customer FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE CASCADE
) ENGINE=InnoDB;
