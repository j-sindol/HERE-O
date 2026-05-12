-- ============================================================
-- LT 스냅샷 재생성 (현실적인 화재/구조 시뮬레이션)
--
-- 규칙:
--   FIRE   → 해당 빌딩의 모든 홈 × 1,080 ticks (3시간)
--   RESCUE → origin_home_id 단 1개 × 1,080 ticks (3시간)
--
-- FIRE  12개 × 평균 69홈 × 1,080 = 약 894,240개
-- RESCUE 3개 × 1홈    × 1,080 =     3,240개
-- ============================================================

BEGIN;

-- 1. 기존 LT incident 스냅샷 삭제
DELETE FROM incident_occupancy_snapshot
WHERE incident_id IN (
    SELECT incident_id FROM incident WHERE ended_by = 'lt-operator'
);

-- 2. 기존 LT incident 삭제
DELETE FROM incident WHERE ended_by = 'lt-operator';

-- 3. incident 15개 재생성 (12 FIRE + 3 RESCUE)
INSERT INTO incident (building_id, origin_home_id, mode, status, started_at, ended_at, ended_by)
SELECT
    b.building_id,
    h.home_id,
    CASE WHEN b.rn % 5 = 0 THEN 'RESCUE' ELSE 'FIRE' END,
    'CLOSED',
    NOW() - ((90 - b.rn * 6) * INTERVAL '1 day'),
    NOW() - ((90 - b.rn * 6) * INTERVAL '1 day') + INTERVAL '3 hours',
    'lt-operator'
FROM (
    SELECT building_id, ROW_NUMBER() OVER (ORDER BY building_id) AS rn
    FROM building
    WHERE name LIKE 'LT_%'
    LIMIT 15
) b
JOIN LATERAL (
    SELECT home_id FROM home
    WHERE building_id = b.building_id
      AND home_id LIKE 'B%'
      AND deleted_at IS NULL
    ORDER BY home_id
    LIMIT 1
) h ON TRUE;

-- 4-A. FIRE 스냅샷: 빌딩의 모든 홈 × 1,080 ticks
INSERT INTO incident_occupancy_snapshot
    (incident_id, home_id, snapshot_at, person_count, vital_status, person_positions, alive_node_esp_nums)
SELECT
    i.incident_id,
    h.home_id,
    i.started_at + (s.tick * INTERVAL '10 seconds'),
    FLOOR(RANDOM() * 5)::int,
    (ARRAY['STABLE','STABLE','STABLE','WEAK','NONE','UNKNOWN'])[FLOOR(RANDOM() * 6 + 1)::int],
    CASE WHEN RANDOM() > 0.4
        THEN jsonb_build_array(jsonb_build_object(
            'x', ROUND((RANDOM()*8+1)::numeric, 2),
            'y', ROUND((RANDOM()*8+1)::numeric, 2)
        ))
        ELSE '[]'::jsonb
    END,
    ARRAY[1,2,3,4,5,6,7]
FROM incident i
JOIN home h ON h.building_id = i.building_id
               AND h.home_id LIKE 'B%'
               AND h.deleted_at IS NULL
CROSS JOIN generate_series(1, 1080) AS s(tick)
WHERE i.ended_by = 'lt-operator'
  AND i.mode = 'FIRE';

-- 4-B. RESCUE 스냅샷: origin_home_id 1개만 × 1,080 ticks
INSERT INTO incident_occupancy_snapshot
    (incident_id, home_id, snapshot_at, person_count, vital_status, person_positions, alive_node_esp_nums)
SELECT
    i.incident_id,
    i.origin_home_id,
    i.started_at + (s.tick * INTERVAL '10 seconds'),
    FLOOR(RANDOM() * 3)::int,
    (ARRAY['STABLE','WEAK','WEAK','NONE','UNKNOWN'])[FLOOR(RANDOM() * 5 + 1)::int],
    CASE WHEN RANDOM() > 0.3
        THEN jsonb_build_array(jsonb_build_object(
            'x', ROUND((RANDOM()*8+1)::numeric, 2),
            'y', ROUND((RANDOM()*8+1)::numeric, 2)
        ))
        ELSE '[]'::jsonb
    END,
    ARRAY[1,2,3,4,5,6,7]
FROM incident i
CROSS JOIN generate_series(1, 1080) AS s(tick)
WHERE i.ended_by = 'lt-operator'
  AND i.mode = 'RESCUE';

COMMIT;

-- 결과 확인
SELECT
    i.mode,
    count(DISTINCT i.incident_id) AS incident_count,
    count(s.snapshot_id) AS total_snapshots,
    min(count(s.snapshot_id)) OVER (PARTITION BY i.mode) AS min_per_incident,
    max(count(s.snapshot_id)) OVER (PARTITION BY i.mode) AS max_per_incident
FROM incident i
LEFT JOIN incident_occupancy_snapshot s ON s.incident_id = i.incident_id
WHERE i.ended_by = 'lt-operator'
GROUP BY i.mode, i.incident_id
ORDER BY i.mode;
