-- V001: Ensure inventory_movements table exists for baseline schema parity
CREATE TABLE IF NOT EXISTS inventory_movements (
    id SERIAL PRIMARY KEY,
    item_id INT NOT NULL REFERENCES inventory_items(id),
    sku VARCHAR(50) NOT NULL,
    movement_type VARCHAR(30) NOT NULL,
    quantity_delta INT NOT NULL,
    stock_after INT NOT NULL,
    reference_code VARCHAR(100),
    reason VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
