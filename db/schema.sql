CREATE DATABASE IF NOT EXISTS deliveryDB;

USE deliveryDB;

CREATE TABLE IF NOT EXISTS app_user (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    first_name    VARCHAR(50)  NOT NULL,
    last_name     VARCHAR(50)  NOT NULL,
    email         VARCHAR(255) NOT NULL,
    phone_number  VARCHAR(30)  NULL,
    user_type     ENUM('customer','courier') NOT NULL,
    UNIQUE KEY uq_user_email     (email),
    UNIQUE KEY uq_user_user_type (user_id, user_type)
);

CREATE TABLE IF NOT EXISTS customer (
    user_id             INT PRIMARY KEY,
    user_type           ENUM('customer','courier') NOT NULL DEFAULT 'customer',
    delivery_address    VARCHAR(255) NOT NULL,
    city                VARCHAR(100) NOT NULL,
    loyalty_points      INT NOT NULL DEFAULT 0,
    referrer_id         INT NULL,
    CONSTRAINT chk_customer_type    CHECK (user_type = 'customer'),
    CONSTRAINT fk_customer_user     FOREIGN KEY (user_id, user_type)
        REFERENCES app_user(user_id, user_type) ON DELETE CASCADE,
    CONSTRAINT fk_customer_referrer FOREIGN KEY (referrer_id)
        REFERENCES customer(user_id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS courier (
    user_id      INT PRIMARY KEY,
    user_type    ENUM('customer','courier') NOT NULL DEFAULT 'courier',
    vehicle_type VARCHAR(50) NOT NULL,
    is_available BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT chk_courier_type CHECK (user_type = 'courier'),
    CONSTRAINT fk_courier_user  FOREIGN KEY (user_id, user_type)
        REFERENCES app_user(user_id, user_type) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS restaurant (
    restaurant_id INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(100) NOT NULL,
    address       VARCHAR(255) NOT NULL,
    city          VARCHAR(100) NOT NULL,
    cuisine_type  VARCHAR(50)  NOT NULL
);

CREATE TABLE IF NOT EXISTS menu_item (
    item_id       INT AUTO_INCREMENT PRIMARY KEY,
    restaurant_id INT NOT NULL,
    name          VARCHAR(100) NOT NULL,
    price         DECIMAL(10,2) NOT NULL,
    is_available  BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT fk_menu_item_restaurant FOREIGN KEY (restaurant_id)
        REFERENCES restaurant(restaurant_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS category (
    category_id INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(50) NOT NULL UNIQUE,
    description TEXT
);

CREATE TABLE IF NOT EXISTS menu_item_category (
    item_id     INT NOT NULL,
    category_id INT NOT NULL,
    PRIMARY KEY (item_id, category_id),
    CONSTRAINT fk_mic_item     FOREIGN KEY (item_id)     REFERENCES menu_item(item_id)  ON DELETE CASCADE,
    CONSTRAINT fk_mic_category FOREIGN KEY (category_id) REFERENCES category(category_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS `order` (
    order_id      INT AUTO_INCREMENT PRIMARY KEY,
    customer_id   INT NOT NULL,
    courier_id    INT NULL,
    restaurant_id INT NOT NULL,
    status        ENUM('placed','confirmed','preparing','picked_up','delivered','cancelled')
                  NOT NULL DEFAULT 'placed',
    order_time    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    delivery_fee  DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    CONSTRAINT fk_order_customer   FOREIGN KEY (customer_id)   REFERENCES customer(user_id)       ON DELETE RESTRICT,
    CONSTRAINT fk_order_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurant(restaurant_id) ON DELETE RESTRICT,
    CONSTRAINT fk_order_courier    FOREIGN KEY (courier_id)    REFERENCES courier(user_id)        ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS order_item (
    order_id   INT NOT NULL,
    item_id    INT NOT NULL,
    quantity   INT NOT NULL CHECK (quantity > 0),
    unit_price DECIMAL(10,2) NOT NULL,
    PRIMARY KEY (order_id, item_id),
    CONSTRAINT fk_oi_order FOREIGN KEY (order_id) REFERENCES `order`(order_id)  ON DELETE CASCADE,
    CONSTRAINT fk_oi_item  FOREIGN KEY (item_id)  REFERENCES menu_item(item_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS order_status_update (
    order_id      INT NOT NULL,
    update_number INT NOT NULL,
    status        ENUM('placed','confirmed','preparing','picked_up','delivered','cancelled') NOT NULL,
    update_time   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    note          TEXT,
    PRIMARY KEY (order_id, update_number),
    CONSTRAINT fk_order_status_update_order FOREIGN KEY (order_id)
        REFERENCES `order`(order_id) ON DELETE CASCADE
);