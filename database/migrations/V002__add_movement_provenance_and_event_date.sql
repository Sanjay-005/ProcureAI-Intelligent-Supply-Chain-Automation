-- V002: Add explicit data_provenance and movement_date to inventory_movements
-- Preserves all historical balances and never infers REAL_OPERATIONAL for unlabeled rows.

ALTER TABLE inventory_movements
    ADD COLUMN IF NOT EXISTS data_provenance VARCHAR(30);

ALTER TABLE inventory_movements
    ADD COLUMN IF NOT EXISTS movement_date DATE;

-- Conservative backfill:
-- 1. Existing rows with explicit synthetic markers -> SYNTHETIC_DEMO
-- 2. All other existing/ambiguous rows -> MANUAL_TEST (never assume REAL_OPERATIONAL)
UPDATE inventory_movements
SET data_provenance = CASE
    WHEN UPPER(COALESCE(reason, '') || ' ' || COALESCE(reference_code, '')) LIKE '%[SYNTHETIC_DEMO]%'
      OR UPPER(COALESCE(reason, '') || ' ' || COALESCE(reference_code, '')) LIKE '%SYNTHETIC%'
      OR UPPER(COALESCE(reference_code, '')) LIKE '%SYN-WO-%'
    THEN 'SYNTHETIC_DEMO'
    ELSE 'MANUAL_TEST'
END
WHERE data_provenance IS NULL;

-- Backfill movement_date from created_at date when missing
UPDATE inventory_movements
SET movement_date = created_at::date
WHERE movement_date IS NULL;

ALTER TABLE inventory_movements
    ALTER COLUMN data_provenance SET DEFAULT 'MANUAL_TEST';

ALTER TABLE inventory_movements
    ALTER COLUMN data_provenance SET NOT NULL;

ALTER TABLE inventory_movements
    ALTER COLUMN movement_date SET DEFAULT CURRENT_DATE;

ALTER TABLE inventory_movements
    ALTER COLUMN movement_date SET NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_inventory_movements_provenance'
    ) THEN
        ALTER TABLE inventory_movements
            ADD CONSTRAINT chk_inventory_movements_provenance
            CHECK (data_provenance IN ('REAL_OPERATIONAL', 'SYNTHETIC_DEMO', 'MANUAL_TEST'));
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_inventory_movements_sku_prov_date
    ON inventory_movements (sku, data_provenance, movement_date);
