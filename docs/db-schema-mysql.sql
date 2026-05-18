-- ================================================================
-- HERE:O — DB 스키마 (ERDCloud import용 MySQL 호환 DDL)
-- ----------------------------------------------------------------
-- 원본: docs/db-schema.md §9 (PostgreSQL DDL)
-- 변환 목적: ERDCloud의 "SQL/DDL Import"가 PostgreSQL 전용 문법을
--          못 받을 가능성에 대비해 MySQL 호환 문법으로 다시 작성.
-- ----------------------------------------------------------------
-- ERDCloud 사용 절차 (메뉴 명칭은 버전에 따라 다를 수 있음):
--   1) https://www.erdcloud.com 로그인 → 새 ERD 생성
--   2) 상단/사이드 메뉴에서 "Import" / "가져오기" / "DDL Import" 찾기
--   3) 본 파일 내용 전체를 복사해서 붙여넣기
--   4) 파싱 실패 시: 아래 [변환 손실 항목] 섹션의 노트를 참고해 수동 보정
-- ----------------------------------------------------------------
-- [변환 손실 항목] — MySQL/ERDCloud에서 표현 안 되는 것
--   1) partial unique (PostgreSQL `... WHERE status='ACTIVE'`)
--      → 일반 INDEX로만 만들고 주석으로 명시. 앱 레벨 검증 필수.
--   2) PostgreSQL `INTEGER[]` 배열 컬럼
--      → MySQL `JSON`으로 대체 (배열 형태로 저장)
--   3) `TIMESTAMPTZ` (timezone-aware)
--      → MySQL `DATETIME` (timezone 정보 손실, UTC 저장 가정)
--   4) `JSONB` → `JSON`
--   5) `BIGSERIAL` → `BIGINT AUTO_INCREMENT`
--   6) `pg_trgm` GIN 인덱스 (부분 문자열 검색)
--      → 일반 INDEX (정확 일치만 빠름) 또는 FULLTEXT 인덱스
--   7) UUID 타입 → `CHAR(36)` (MySQL 8.0+는 UUID() 함수 지원)
-- ================================================================

-- =========================================
-- building
-- =========================================
CREATE TABLE building (
    building_id     BIGINT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(200) NOT NULL,
    address         VARCHAR(500) NOT NULL,
    floor_count     INT NOT NULL CHECK (floor_count > 0),
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at      DATETIME NULL COMMENT '소프트 삭제'
) COMMENT='건물';

CREATE INDEX idx_building_name ON building (name);
CREATE INDEX idx_building_address ON building (address);
-- NOTE: 원본 PG는 gin_trgm 인덱스 (부분 문자열 검색용). MySQL은 FULLTEXT 또는 LIKE 풀스캔 대체.


-- =========================================
-- floor_plan
-- =========================================
CREATE TABLE floor_plan (
    floor_plan_id   BIGINT AUTO_INCREMENT PRIMARY KEY,
    building_id     BIGINT NOT NULL,
    category        VARCHAR(10) NOT NULL CHECK (category IN ('FLOOR', 'HOME')),
    type_code       VARCHAR(20) NOT NULL COMMENT "'A', 'B' ...",
    s3_image_key    VARCHAR(500) NOT NULL,
    mongo_doc_id    VARCHAR(100) NULL COMMENT 'MongoDB floor_plans._id',
    ocr_status      VARCHAR(30) NOT NULL
                      CHECK (ocr_status IN ('PENDING_UPLOAD', 'PROCESSING', 'DONE', 'FAILED')),
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_floor_plan_building_category_type
        UNIQUE (building_id, category, type_code),
    CONSTRAINT fk_floor_plan_building
        FOREIGN KEY (building_id) REFERENCES building(building_id)
) COMMENT='건물 단위 공유 도면 (FLOOR / HOME 카테고리)';

CREATE INDEX idx_floor_plan_building ON floor_plan (building_id);
CREATE INDEX idx_floor_plan_category ON floor_plan (building_id, category);


-- =========================================
-- floor
-- =========================================
CREATE TABLE floor (
    building_id     BIGINT NOT NULL,
    floor_number    INT NOT NULL,
    floor_plan_id   BIGINT NULL COMMENT 'NULL=미매핑. category=FLOOR 만 허용 (앱 검증)',
    created_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (building_id, floor_number),
    CONSTRAINT fk_floor_building
        FOREIGN KEY (building_id) REFERENCES building(building_id) ON DELETE CASCADE,
    CONSTRAINT fk_floor_plan
        FOREIGN KEY (floor_plan_id) REFERENCES floor_plan(floor_plan_id)
) COMMENT='층';

CREATE INDEX idx_floor_plan_id ON floor (floor_plan_id);


-- =========================================
-- home (세대)
-- =========================================
CREATE TABLE home (
    home_id             VARCHAR(50) PRIMARY KEY COMMENT 'HOME-{buildingId}-{floor02d}{seq02d} 형식 (예: HOME-101-1201). MQTT 토픽 변수와 동일',
    building_id         BIGINT NOT NULL,
    floor_number        INT NOT NULL,
    home_seq            INT NOT NULL COMMENT '층 내 순번 (1, 2, 3, ...)',
    home_number         VARCHAR(20) NOT NULL COMMENT 'UI 라벨 (1201호)',
    home_plan_id        BIGINT NULL COMMENT 'category=HOME 만 허용 (앱 검증)',
    floor_plan_zone_id  VARCHAR(50) NULL COMMENT '소속 층 FLOOR 도면 polygon zone 식별자',
    created_at          DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at          DATETIME NULL,
    CONSTRAINT uq_home_building_floor_seq
        UNIQUE (building_id, floor_number, home_seq),
    CONSTRAINT fk_home_building
        FOREIGN KEY (building_id) REFERENCES building(building_id),
    CONSTRAINT fk_home_floor
        FOREIGN KEY (building_id, floor_number) REFERENCES floor(building_id, floor_number),
    CONSTRAINT fk_home_plan
        FOREIGN KEY (home_plan_id) REFERENCES floor_plan(floor_plan_id)
) COMMENT='세대 (호실)';

CREATE INDEX idx_home_building ON home (building_id);
CREATE INDEX idx_home_building_floor ON home (building_id, floor_number);
CREATE INDEX idx_home_plan_id ON home (home_plan_id);


-- =========================================
-- rpi_device
-- =========================================
CREATE TABLE rpi_device (
    rpi_device_id   VARCHAR(100) PRIMARY KEY COMMENT 'RPI-MAC-...',
    home_id         VARCHAR(50) NOT NULL UNIQUE COMMENT '세대당 1대',
    registered_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at    DATETIME NULL COMMENT 'healthcheck 최종 수신',
    CONSTRAINT fk_rpi_home FOREIGN KEY (home_id) REFERENCES home(home_id)
) COMMENT='Raspberry Pi 게이트웨이';


-- =========================================
-- fire_sensor (화재경보기)
-- =========================================
CREATE TABLE fire_sensor (
    serial_number   VARCHAR(100) PRIMARY KEY COMMENT 'FS-7F12-9933',
    home_id         VARCHAR(50) NOT NULL UNIQUE COMMENT '세대당 1대',
    registered_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at    DATETIME NULL,
    CONSTRAINT fk_fire_sensor_home FOREIGN KEY (home_id) REFERENCES home(home_id)
) COMMENT='화재경보기 (자체 MQTT 디바이스)';


-- =========================================
-- esp_node
-- =========================================
CREATE TABLE esp_node (
    home_id         VARCHAR(50) NOT NULL,
    esp_num         INT NOT NULL COMMENT '디바이스가 MQTT로 보내는 숫자 ID. 세대 내 고유',
    x               DECIMAL(10, 4) NOT NULL COMMENT 'HOME 도면 컨테이너 기준 정규화 x (0~1, Sprint 6)',
    y               DECIMAL(10, 4) NOT NULL COMMENT 'HOME 도면 컨테이너 기준 정규화 y (0~1, Sprint 6)',
    registered_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at    DATETIME NULL COMMENT 'occupancy alive_node 최종 포함',
    PRIMARY KEY (home_id, esp_num),
    CONSTRAINT fk_esp_node_home FOREIGN KEY (home_id) REFERENCES home(home_id)
) COMMENT='ESP32 노드';

CREATE INDEX idx_esp_node_home ON esp_node (home_id);


-- =========================================
-- baseline
-- =========================================
CREATE TABLE baseline (
    baseline_id                 BIGINT AUTO_INCREMENT PRIMARY KEY,
    home_id                     VARCHAR(50) NOT NULL,
    baseline_version            INT NOT NULL COMMENT '세대 내 단조증가',
    session_id                  CHAR(36) NOT NULL COMMENT 'WS 업로드 세션 UUID',
    trigger_reason              VARCHAR(30) NOT NULL
                                  CHECK (trigger_reason IN ('INSTALL', 'MANUAL_RECALIBRATION')),
    status                      VARCHAR(20) NOT NULL
                                  CHECK (status IN ('ACTIVE', 'SUPERSEDED', 'FAILED')),
    n_links                     INT NOT NULL,
    n_subcarriers               INT NOT NULL,
    n_modes                     INT NOT NULL,
    variance_explained          DECIMAL(6, 4) NULL,
    baseline_eigenvalue_count   INT NULL,
    mongo_doc_id                VARCHAR(100) NULL COMMENT 'MongoDB baseline_values._id',
    calibrated_at               DATETIME NULL,
    triggered_at                DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_baseline_home_version UNIQUE (home_id, baseline_version),
    CONSTRAINT fk_baseline_home FOREIGN KEY (home_id) REFERENCES home(home_id)
) COMMENT='Baseline 메타';

CREATE INDEX idx_baseline_home_status ON baseline (home_id, status);
-- NOTE: 원본 PG의 partial unique (WHERE status='ACTIVE')는 MySQL 미지원
--       → 세대당 ACTIVE 1개 보장은 애플리케이션 레벨에서 강제


-- =========================================
-- incident
-- =========================================
CREATE TABLE incident (
    incident_id     BIGINT AUTO_INCREMENT PRIMARY KEY,
    building_id     BIGINT NOT NULL,
    origin_home_id  VARCHAR(50) NOT NULL COMMENT 'FIRE: 발화점 / RESCUE: 대상 세대',
    mode            VARCHAR(20) NOT NULL CHECK (mode IN ('FIRE', 'RESCUE')),
    status          VARCHAR(20) NOT NULL CHECK (status IN ('ACTIVE', 'CLOSED')),
    started_at      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended_at        DATETIME NULL,
    ended_by        VARCHAR(100) NULL COMMENT '인증 도입 시 사용자 식별',
    signal_loss     BOOLEAN NOT NULL DEFAULT FALSE,
    CONSTRAINT fk_incident_building
        FOREIGN KEY (building_id) REFERENCES building(building_id),
    CONSTRAINT fk_incident_origin_home
        FOREIGN KEY (origin_home_id) REFERENCES home(home_id)
) COMMENT='이벤트 (FIRE / RESCUE)';

CREATE INDEX idx_incident_building_status ON incident (building_id, status);
CREATE INDEX idx_incident_status_started ON incident (status, started_at);
CREATE INDEX idx_incident_origin_home ON incident (origin_home_id);
-- NOTE: 원본 PG의 partial unique (WHERE status='ACTIVE')는 MySQL 미지원
--       → 건물당 ACTIVE 1개 보장은 애플리케이션 레벨에서 강제


-- =========================================
-- incident_occupancy_snapshot
-- =========================================
CREATE TABLE incident_occupancy_snapshot (
    snapshot_id             BIGINT AUTO_INCREMENT PRIMARY KEY,
    incident_id             BIGINT NOT NULL,
    home_id                 VARCHAR(50) NOT NULL,
    snapshot_at             DATETIME NOT NULL,
    person_count            INT NOT NULL,
    vital_status            VARCHAR(20) NOT NULL
                              CHECK (vital_status IN ('STABLE', 'WEAK', 'NONE', 'UNKNOWN')),
    person_positions        JSON NOT NULL COMMENT '[{zoneId, label, x, y, confidence}] — x, y 는 HOME 도면 정규화 (0~1, Sprint 6)',
    alive_node_esp_nums     JSON NOT NULL COMMENT '디바이스 원본 alive_node (PG INTEGER[] → JSON 배열)',
    CONSTRAINT fk_snapshot_incident
        FOREIGN KEY (incident_id) REFERENCES incident(incident_id) ON DELETE CASCADE,
    CONSTRAINT fk_snapshot_home
        FOREIGN KEY (home_id) REFERENCES home(home_id)
) COMMENT='이벤트 진행 중 10초 주기 occupancy 저장 (사후 리포트용)';

CREATE INDEX idx_snapshot_incident_home_time
    ON incident_occupancy_snapshot (incident_id, home_id, snapshot_at);


-- ================================================================
-- MongoDB 컬렉션은 본 DDL에 포함하지 않음 (RDB가 아님).
-- ERD에서 시각화하려면 ERDCloud에서 수동으로 다음 3개 "가상 테이블"을 추가:
--   - mongo__floor_plans     (PG floor_plan.mongo_doc_id ↔ _id)
--   - mongo__baseline_values (PG baseline.mongo_doc_id   ↔ _id)
--   - mongo__raw_csi_chunks  (PG baseline.session_id     ↔ sessionId)
-- 컬럼 정의는 docs/db-schema.md §3 참조.
-- ================================================================
