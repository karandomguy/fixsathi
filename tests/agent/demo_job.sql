-- Temporary job 4821 for testing A1 before Bodke's seeds (db/seed/) land. Safe to run twice.
-- docker compose exec -T db psql -U fixsathi -d fixsathi < tests/agent/demo_job.sql
INSERT INTO job_cards (job_id, technician, customer_area, appliance, unit_type, refrigerant, brand, complaint)
VALUES ('4821', 'Ravi', 'HSR Layout', '1.5 ton split AC (fixed speed)', 'fixed_speed', 'R32', 'Brand X',
        'Not cooling; outdoor fan not running')
ON CONFLICT (job_id) DO NOTHING;
