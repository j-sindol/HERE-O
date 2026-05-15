-- ============================================================
-- HERE:O 부하 테스트용 추가 목 데이터 (v2)
-- 기존 데이터 유지, 추가만 함
-- 식별자: 빌딩명 'LT_' 접두사
--
-- 추가 규모:
--   빌딩:     150개
--   홈:     ~9,000개 (층당 6개, 8~15층)
--   ESP:   ~63,000개 (홈당 7개)
--   RPi:    ~9,000개
--   화재감지기: ~9,000개
--   incident:   15개 (CLOSED, 장시간 화재 시뮬레이션)
--   스냅샷:  ~100,000개 (incident당 20홈 × 350 ticks = 7,000개)
-- ============================================================

BEGIN;

-- ============================================================
-- 1. building (150개, 'LT_' 접두사로 식별)
-- ============================================================
INSERT INTO building (name, address, floor_count)
SELECT
    'LT_' ||
    (ARRAY['강남','서초','마포','용산','성동','광진','동대문','중랑',
            '성북','강북','도봉','노원','은평','서대문','양천','강서',
            '구로','금천','영등포','동작','관악','강동','송파','중구',
            '종로','하남','성남','고양','부천','수원'])[((s-1) % 30) + 1] ||
    (ARRAY['힐스테이트','자이','래미안','아이파크','이편한세상','푸르지오',
            'e편한세상','더샵','롯데캐슬','SK뷰','한화포레나','호반베르디움'])[((s-1) % 12) + 1] ||
    ' ' || s || '동',
    (ARRAY['서울시 강남구','서울시 서초구','서울시 마포구','서울시 용산구',
            '서울시 성동구','서울시 광진구','서울시 노원구','서울시 관악구',
            '경기도 성남시','경기도 고양시'])[((s-1) % 10) + 1] ||
    ' 부하테스트로 ' || (s * 3 % 500 + 1) || '번길',
    (s % 8) + 8   -- 8~15층
FROM generate_series(1, 150) s;

-- ============================================================
-- 2. floor
-- ============================================================
INSERT INTO floor (building_id, floor_number)
SELECT b.building_id, f.floor_number
FROM building b
CROSS JOIN LATERAL generate_series(1, b.floor_count) AS f(floor_number)
WHERE b.name LIKE 'LT_%'
ON CONFLICT DO NOTHING;

-- ============================================================
-- 3. home (층당 6세대)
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
CROSS JOIN generate_series(1, 6) AS h(home_seq)
WHERE b.name LIKE 'LT_%'
ON CONFLICT (home_id) DO NOTHING;

-- ============================================================
-- 4. esp_node (홈당 7개)
-- ============================================================
INSERT INTO esp_node (home_id, esp_num, x, y)
SELECT
    h.home_id,
    e.esp_num,
    ROUND((RANDOM() * 9 + 0.5)::numeric, 4),
    ROUND((RANDOM() * 9 + 0.5)::numeric, 4)
FROM home h
CROSS JOIN generate_series(1, 7) AS e(esp_num)
WHERE h.home_id LIKE 'B%'
  AND h.building_id IN (SELECT building_id FROM building WHERE name LIKE 'LT_%')
ON CONFLICT (home_id, esp_num) DO NOTHING;

-- ============================================================
-- 5. rpi_device (홈당 1개)
-- ============================================================
INSERT INTO rpi_device (rpi_device_id, home_id, last_seen_at)
SELECT
    'LT-RPI-' || home_id,
    home_id,
    NOW() - (RANDOM() * INTERVAL '1 hour')
FROM home
WHERE home_id LIKE 'B%'
  AND building_id IN (SELECT building_id FROM building WHERE name LIKE 'LT_%')
ON CONFLICT (home_id) DO NOTHING;

-- ============================================================
-- 6. fire_sensor (홈당 1개)
-- ============================================================
INSERT INTO fire_sensor (serial_number, home_id, last_seen_at)
SELECT
    'LT-FS-' || home_id,
    home_id,
    NOW() - (RANDOM() * INTERVAL '1 hour')
FROM home
WHERE home_id LIKE 'B%'
  AND building_id IN (SELECT building_id FROM building WHERE name LIKE 'LT_%')
ON CONFLICT (home_id) DO NOTHING;

-- ============================================================
-- 7. incident (CLOSED, LT 빌딩 15개에 1개씩)
--    각각 다른 시점에 발생한 장시간 화재 시뮬레이션
-- ============================================================
INSERT INTO incident (building_id, origin_home_id, mode, status, started_at, ended_at, ended_by)
SELECT
    b.building_id,
    h.home_id,
    CASE WHEN row_num % 4 = 0 THEN 'RESCUE' ELSE 'FIRE' END,
    'CLOSED',
    NOW() - ((60 - row_num * 4) * INTERVAL '1 day'),
    NOW() - ((60 - row_num * 4) * INTERVAL '1 day') + INTERVAL '4 hours',
    'lt-operator'
FROM (
    SELECT
        building_id,
        ROW_NUMBER() OVER (ORDER BY building_id) AS row_num
    FROM building
    WHERE name LIKE 'LT_%'
    LIMIT 15
) b
JOIN LATERAL (
    SELECT home_id FROM home
    WHERE building_id = b.building_id
      AND home_id LIKE 'B%'
    ORDER BY home_id
    LIMIT 1
) h ON TRUE;

-- ============================================================
-- 8. incident_occupancy_snapshot
--    incident당 20개 홈 × 350 ticks (10초 간격) = 7,000개
--    15 incidents × 7,000 = 105,000개
-- ============================================================
INSERT INTO incident_occupancy_snapshot
    (incident_id, home_id, snapshot_at, person_count, vital_status, person_positions, alive_node_esp_nums)
SELECT
    i.incident_id,
    h.home_id,
    i.started_at + (s.tick * INTERVAL '10 seconds'),
    FLOOR(RANDOM() * 5)::int,
    (ARRAY['STABLE','STABLE','STABLE','WEAK','NONE','UNKNOWN'])[FLOOR(RANDOM() * 6 + 1)::int],
    CASE WHEN RANDOM() > 0.3
        THEN jsonb_build_array(
            jsonb_build_object('x', ROUND((RANDOM()*8+1)::numeric, 2), 'y', ROUND((RANDOM()*8+1)::numeric, 2))
        )
        ELSE '[]'::jsonb
    END,
    ARRAY[1,2,3,4,5]
FROM incident i
JOIN LATERAL (
    SELECT home_id FROM home
    WHERE building_id = i.building_id
      AND home_id LIKE 'B%'
    ORDER BY home_id
    LIMIT 20
) h ON TRUE
CROSS JOIN generate_series(1, 350) AS s(tick)
WHERE i.ended_by = 'lt-operator';

COMMIT;

-- ============================================================
-- 결과 확인
-- ============================================================
SELECT relname AS table_name, n_live_tup AS rows
FROM pg_stat_user_tables
WHERE relname NOT IN ('flyway_schema_history')
ORDER BY n_live_tup DESC;
