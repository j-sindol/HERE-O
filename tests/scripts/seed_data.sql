-- ============================================================
-- HERE:O 부하 테스트용 목 데이터 시드
-- 실제 스키마 기준 (V2 마이그레이션 적용됨):
--   building: building_code 없음
--   esp_node: PK = (home_id, esp_num), node_id 없음
-- 규모: 빌딩 50개 / 세대 750개 / ESP 2,250개 / incident ~200개
-- 실행: docker exec postgres psql -U hereo -d hereo -f /tmp/seed_data.sql
-- ============================================================

BEGIN;

-- ============================================================
-- 1. building (50개)
-- ============================================================
INSERT INTO building (name, address, floor_count)
SELECT
    (ARRAY[
        '한강','마포','강남','서초','송파','용산','종로','중구',
        '성동','광진','동대문','중랑','성북','강북','도봉','노원',
        '은평','서대문','양천','강서','구로','금천','영등포','동작',
        '관악','강동','하남','과천','성남','고양','부천','수원',
        '안양','안산','평택','의정부','파주','광명','군포','오산'
    ])[((s-1) % 40) + 1] || ' ' ||
    (ARRAY['아파트','오피스텔','빌라','주상복합','타운하우스'])[((s-1) % 5) + 1] ||
    ' ' || s || '단지',
    '서울시 ' ||
    (ARRAY['강남구','마포구','종로구','용산구','송파구','성동구','영등포구','관악구','동작구','노원구'])[((s-1) % 10) + 1] ||
    ' 테스트로 ' || (s * 7 % 200 + 1) || '번길',
    (s % 10) + 3
FROM generate_series(1, 50) s;

-- ============================================================
-- 2. floor (빌딩당 floor_count개) — 새로 추가된 빌딩만
-- ============================================================
INSERT INTO floor (building_id, floor_number)
SELECT b.building_id, f.floor_number
FROM building b
CROSS JOIN LATERAL generate_series(1, b.floor_count) AS f(floor_number)
WHERE b.name LIKE '%단지'
ON CONFLICT DO NOTHING;

-- ============================================================
-- 3. home (각 층마다 3세대씩)
-- ============================================================
INSERT INTO home (home_id, building_id, floor_number, home_seq, home_number)
SELECT
    'B' || b.building_id || 'F' || f.floor_number || 'H' || h.home_seq,
    b.building_id,
    f.floor_number,
    h.home_seq,
    f.floor_number::text || LPAD(h.home_seq::text, 2, '0')
FROM building b
JOIN floor f ON f.building_id = b.building_id
CROSS JOIN generate_series(1, 3) AS h(home_seq)
WHERE b.name LIKE '%단지'
ON CONFLICT (home_id) DO NOTHING;

-- ============================================================
-- 4. esp_node (세대당 3개) — PK: (home_id, esp_num)
-- ============================================================
INSERT INTO esp_node (home_id, esp_num, x, y)
SELECT
    h.home_id,
    e.esp_num,
    ROUND((RANDOM() * 8 + 1)::numeric, 4),
    ROUND((RANDOM() * 8 + 1)::numeric, 4)
FROM home h
CROSS JOIN generate_series(1, 3) AS e(esp_num)
WHERE h.home_id LIKE 'B%'
ON CONFLICT (home_id, esp_num) DO NOTHING;

-- ============================================================
-- 5. rpi_device (세대당 1개)
-- ============================================================
INSERT INTO rpi_device (rpi_device_id, home_id, last_seen_at)
SELECT
    'RPI-' || home_id,
    home_id,
    NOW() - (RANDOM() * INTERVAL '1 hour')
FROM home
WHERE home_id LIKE 'B%'
ON CONFLICT (home_id) DO NOTHING;

-- ============================================================
-- 6. fire_sensor (세대당 1개)
-- ============================================================
INSERT INTO fire_sensor (serial_number, home_id, last_seen_at)
SELECT
    'FS-' || home_id,
    home_id,
    NOW() - (RANDOM() * INTERVAL '1 hour')
FROM home
WHERE home_id LIKE 'B%'
ON CONFLICT (home_id) DO NOTHING;

-- ============================================================
-- 7. incident (CLOSED, 빌딩당 4개 → 총 ~200개)
-- ============================================================
INSERT INTO incident (building_id, origin_home_id, mode, status, started_at, ended_at, ended_by)
SELECT
    b.building_id,
    h.home_id,
    CASE WHEN (row_num % 3 = 0) THEN 'RESCUE' ELSE 'FIRE' END,
    'CLOSED',
    NOW() - ((30 - row_num) * INTERVAL '1 day') - INTERVAL '2 hours',
    NOW() - ((30 - row_num) * INTERVAL '1 day'),
    'test-operator'
FROM (
    SELECT
        b.building_id,
        h.home_id,
        ROW_NUMBER() OVER (PARTITION BY b.building_id ORDER BY h.home_id) AS row_num
    FROM building b
    JOIN home h ON h.building_id = b.building_id AND h.home_id LIKE 'B%'
    WHERE b.name LIKE '%단지'
) sub
JOIN building b ON b.building_id = sub.building_id
JOIN home h ON h.home_id = sub.home_id
WHERE sub.row_num <= 4;

-- ============================================================
-- 8. incident_occupancy_snapshot (incident당 홈 3개 × tick 10개)
-- ============================================================
INSERT INTO incident_occupancy_snapshot
    (incident_id, home_id, snapshot_at, person_count, vital_status, person_positions, alive_node_esp_nums)
SELECT
    i.incident_id,
    h.home_id,
    i.started_at + (s.tick * INTERVAL '10 seconds'),
    FLOOR(RANDOM() * 4)::int,
    (ARRAY['STABLE','STABLE','STABLE','WEAK','NONE'])[FLOOR(RANDOM() * 5 + 1)::int],
    '[]'::jsonb,
    ARRAY[1,2,3]
FROM incident i
JOIN LATERAL (
    SELECT home_id FROM home
    WHERE building_id = i.building_id
      AND home_id LIKE 'B%'
    ORDER BY home_id
    LIMIT 3
) h ON TRUE
CROSS JOIN generate_series(0, 9) AS s(tick)
WHERE i.status = 'CLOSED';

COMMIT;

-- 결과 확인
SELECT relname AS table_name, n_live_tup AS rows
FROM pg_stat_user_tables
WHERE relname NOT IN ('flyway_schema_history')
ORDER BY n_live_tup DESC;
