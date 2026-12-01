-- V003: Add explicit demand_source separation on inventory_movements and demo BOM/work-order tables.
-- Preserves all historical rows and never labels demo/derived records as REAL_OPERATIONAL.

ALTER TABLE inventory_movements
    ADD COLUMN IF NOT EXISTS demand_source VARCHAR(40);

UPDATE inventory_movements
SET demand_source = 'DIRECT_PRODUCTION_ISSUE'
WHERE UPPER(movement_type) = 'PRODUCTION_ISSUE'
  AND demand_source IS NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_inventory_movements_demand_source'
    ) THEN
        ALTER TABLE inventory_movements
            ADD CONSTRAINT chk_inventory_movements_demand_source
            CHECK (demand_source IS NULL OR demand_source IN ('DIRECT_PRODUCTION_ISSUE', 'DERIVED_BOM_DEMAND'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_inventory_movements_sku_source_prov_date
    ON inventory_movements (sku, demand_source, data_provenance, movement_date);

CREATE TABLE IF NOT EXISTS bom_products (
    id SERIAL PRIMARY KEY,
    product_code VARCHAR(50) UNIQUE NOT NULL,
    product_name VARCHAR(150) NOT NULL,
    is_demo BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bom_components (
    id SERIAL PRIMARY KEY,
    bom_product_id INT NOT NULL REFERENCES bom_products(id) ON DELETE CASCADE,
    item_id INT NOT NULL REFERENCES inventory_items(id),
    component_sku VARCHAR(50) NOT NULL,
    quantity_per_unit INT NOT NULL CHECK (quantity_per_unit > 0),
    UNIQUE (bom_product_id, component_sku)
);

CREATE TABLE IF NOT EXISTS demo_work_orders (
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

-- Seed demo BOM assemblies from existing catalog SKUs (idempotent)
INSERT INTO bom_products (product_code, product_name, is_demo)
VALUES
    ('LAPTOP-PRO-15', 'ABC ProBook 15 Laptop (Demo BOM)', TRUE),
    ('LAPTOP-WORKSTATION-2BAT', 'ABC Mobile Workstation Dual-Battery Pack (Demo BOM)', TRUE)
ON CONFLICT (product_code) DO NOTHING;

INSERT INTO bom_components (bom_product_id, item_id, component_sku, quantity_per_unit)
SELECT p.id, i.id, i.sku, v.qty_per_unit
FROM (
    VALUES
        ('LAPTOP-PRO-15', 'BAT-LI-65WH', 1),
        ('LAPTOP-PRO-15', 'CPU-I7-13700H', 1),
        ('LAPTOP-PRO-15', 'SSD-NVME-1TB', 1),
        ('LAPTOP-PRO-15', 'DISP-OLED-15FHD', 1),
        ('LAPTOP-PRO-15', 'CAM-MOD-4K', 1),
        ('LAPTOP-WORKSTATION-2BAT', 'BAT-LI-65WH', 2),
        ('LAPTOP-WORKSTATION-2BAT', 'CPU-I7-13700H', 1),
        ('LAPTOP-WORKSTATION-2BAT', 'SSD-NVME-1TB', 2)
) AS v(product_code, sku, qty_per_unit)
JOIN bom_products p ON p.product_code = v.product_code
JOIN inventory_items i ON i.sku = v.sku
ON CONFLICT (bom_product_id, component_sku) DO NOTHING;
