-- V2 building.building_code 제거 및 esp_node PK 재설계
-- Refs: S14P31A206-371

-- =========================================
-- building: building_code 칼럼 제거
--   homeId 형식이 'HOME-{buildingCode}-...' 에서 'HOME-{buildingId}-...' 로 전환됨에 따라
--   building_code 칼럼은 의미를 잃음. building_id (BIGSERIAL) 가 사람 식별자 역할도 겸함.
-- =========================================
ALTER TABLE building DROP COLUMN building_code;

-- =========================================
-- esp_node: PK를 (home_id, esp_num) 복합키로 재설계
--   기존 node_id (string PK) 제거. 사용자는 espNum (1, 2, 3...)만 입력하면 되도록.
--   외부 API 식별자도 (homeId, espNum) 조합으로 통일.
-- =========================================
ALTER TABLE esp_node DROP CONSTRAINT esp_node_pkey;
ALTER TABLE esp_node DROP COLUMN node_id;
ALTER TABLE esp_node DROP CONSTRAINT uq_esp_node_home_num;
ALTER TABLE esp_node ADD CONSTRAINT esp_node_pkey PRIMARY KEY (home_id, esp_num);
