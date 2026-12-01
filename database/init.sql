-- 1. Users & Role-Based Access
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(30) NOT NULL CHECK (role IN ('INVENTORY_MGR', 'PROCUREMENT_OFFICER', 'PURCHASE_MGR', 'FINANCE')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Suppliers
CREATE TABLE suppliers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    contact_email VARCHAR(150) NOT NULL,
    on_time_delivery_rate DECIMAL(5,2) DEFAULT 100.00,
    quality_rating DECIMAL(3,2) DEFAULT 5.00,
    total_orders_fulfilled INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. Inventory Items
CREATE TABLE inventory_items (
    id SERIAL PRIMARY KEY,
    sku VARCHAR(50) UNIQUE NOT NULL,
    name VARCHAR(150) NOT NULL,
    category VARCHAR(100),
    current_stock INT NOT NULL DEFAULT 0,
    reorder_threshold INT NOT NULL,
    avg_daily_consumption DECIMAL(10,2) DEFAULT 0.00,
    unit_cost_estimate DECIMAL(12,2),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 4. Purchase Requisitions
CREATE TABLE purchase_requisitions (
    id SERIAL PRIMARY KEY,
    item_id INT REFERENCES inventory_items(id),
    requested_quantity INT NOT NULL,
    estimated_total_amount DECIMAL(14,2) NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'OPEN' 
        CHECK (status IN ('OPEN', 'QUOTES_RECEIVED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CONVERTED_TO_PO')),
    required_approver_role VARCHAR(30),
    created_by INT REFERENCES users(id),
    approved_by INT REFERENCES users(id),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 5. Supplier Quotations
CREATE TABLE quotations (
    id SERIAL PRIMARY KEY,
    requisition_id INT REFERENCES purchase_requisitions(id) ON DELETE CASCADE,
    supplier_id INT REFERENCES suppliers(id),
    unit_price DECIMAL(12,2) NOT NULL,
    total_price DECIMAL(14,2) NOT NULL,
    delivery_days INT NOT NULL,
    payment_terms VARCHAR(100),
    ai_overall_score DECIMAL(5,2),
    ai_recommendation_reason TEXT,
    raw_pdf_path VARCHAR(255),
    is_selected BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 6. Purchase Orders
CREATE TABLE purchase_orders (
    id SERIAL PRIMARY KEY,
    po_number VARCHAR(50) UNIQUE NOT NULL,
    requisition_id INT REFERENCES purchase_requisitions(id),
    supplier_id INT REFERENCES suppliers(id),
    quotation_id INT REFERENCES quotations(id),
    total_amount DECIMAL(14,2) NOT NULL,
    expected_delivery_date DATE NOT NULL,
    status VARCHAR(30) NOT NULL DEFAULT 'PO_SENT'
        CHECK (status IN ('PO_SENT', 'IN_TRANSIT', 'DELAYED', 'DELIVERED', 'COMPLETED')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 7. Goods Receipts & Invoices
CREATE TABLE goods_receipts (
    id SERIAL PRIMARY KEY,
    po_id INT UNIQUE REFERENCES purchase_orders(id),
    received_quantity INT NOT NULL,
    damaged_quantity INT DEFAULT 0,
    received_by INT REFERENCES users(id),
    received_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE invoices (
    id SERIAL PRIMARY KEY,
    invoice_number VARCHAR(100) UNIQUE NOT NULL,
    po_id INT REFERENCES purchase_orders(id),
    extracted_quantity INT NOT NULL,
    extracted_unit_price DECIMAL(12,2) NOT NULL,
    extracted_total_amount DECIMAL(14,2) NOT NULL,
    match_status VARCHAR(30) DEFAULT 'PENDING'
        CHECK (match_status IN ('PENDING', 'MATCHED', 'DISCREPANCY_FLAGGED')),
    discrepancy_notes TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 8. Inventory Movement Audit Ledger
CREATE TABLE inventory_movements (
    id SERIAL PRIMARY KEY,
    item_id INT NOT NULL REFERENCES inventory_items(id),
    sku VARCHAR(50) NOT NULL,
    movement_type VARCHAR(30) NOT NULL,
    quantity_delta INT NOT NULL,
    stock_after INT NOT NULL,
    reference_code VARCHAR(100),
    reason VARCHAR(255),
    data_provenance VARCHAR(30) NOT NULL DEFAULT 'MANUAL_TEST'
        CHECK (data_provenance IN ('REAL_OPERATIONAL', 'SYNTHETIC_DEMO', 'MANUAL_TEST')),
    demand_source VARCHAR(40)
        CHECK (demand_source IS NULL OR demand_source IN ('DIRECT_PRODUCTION_ISSUE', 'DERIVED_BOM_DEMAND')),
    movement_date DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_inventory_movements_sku_prov_date
    ON inventory_movements (sku, data_provenance, movement_date);

-- 9. Demo Bill of Materials & Work Orders
CREATE TABLE bom_products (
    id SERIAL PRIMARY KEY,
    product_code VARCHAR(50) UNIQUE NOT NULL,
    product_name VARCHAR(150) NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE bom_components (
    id SERIAL PRIMARY KEY,
    bom_product_id INT NOT NULL REFERENCES bom_products(id) ON DELETE CASCADE,
    item_id INT NOT NULL REFERENCES inventory_items(id),
    component_sku VARCHAR(50) NOT NULL,
    quantity_per_unit INT NOT NULL CHECK (quantity_per_unit > 0),
    UNIQUE (bom_product_id, component_sku)
);

CREATE TABLE demo_work_orders (
    id SERIAL PRIMARY KEY,
    work_order_code VARCHAR(80) UNIQUE NOT NULL,
    bom_product_id INT NOT NULL REFERENCES bom_products(id),
    finished_quantity INT NOT NULL CHECK (finished_quantity > 0),
    work_order_date DATE NOT NULL DEFAULT CURRENT_DATE,
    data_provenance VARCHAR(30) NOT NULL DEFAULT 'SYNTHETIC_DEMO'
        CHECK (data_provenance IN ('SYNTHETIC_DEMO', 'MANUAL_TEST')),
    status VARCHAR(30) NOT NULL DEFAULT 'EXPANDED',
    notes VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 10. Schema Migration Tracking
CREATE TABLE schema_migrations (
    version VARCHAR(100) PRIMARY KEY,
    checksum VARCHAR(64) NOT NULL,
    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Seed Initial Data for ABC Electronics
INSERT INTO users (name, email, password_hash, role) VALUES
('Arjun Nair', 'inventory@abcelectronics.in', '$2a$10$dummyhashfornow1234567890', 'INVENTORY_MGR'),
('Priya Menon', 'procurement@abcelectronics.in', '$2a$10$dummyhashfornow1234567890', 'PROCUREMENT_OFFICER'),
('Vikram Rao', 'manager@abcelectronics.in', '$2a$10$dummyhashfornow1234567890', 'PURCHASE_MGR'),
('Meera Krishnan', 'finance@abcelectronics.in', '$2a$10$dummyhashfornow1234567890', 'FINANCE');

INSERT INTO suppliers (name, contact_email, on_time_delivery_rate, quality_rating, total_orders_fulfilled) VALUES
('Apex Semiconductors Ltd', 'sales@apexsemi.com', 96.50, 4.85, 142),
('VoltCore Power Solutions', 'orders@voltcore.in', 74.00, 4.10, 58),
('NexGen Components India', 'quotes@nexgencomp.com', 91.20, 4.65, 110);

INSERT INTO inventory_items (sku, name, category, current_stock, reorder_threshold, avg_daily_consumption, unit_cost_estimate) VALUES
('BAT-LI-65WH', '65Wh Li-Ion Laptop Battery', 'Power', 85, 150, 20.00, 480.00),
('CPU-I7-13700H', 'Intel Core i7-13700H Processor', 'Compute', 220, 100, 18.00, 14500.00),
('SSD-NVME-1TB', '1TB PCIe Gen4 NVMe SSD', 'Storage', 95, 120, 19.00, 4200.00);