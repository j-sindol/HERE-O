-- V1 초기 스키마
-- 출처: docs/db-schema.md §9 (전체 DDL — 마이그레이션 베이스)
-- 생성 순서 (FK 의존):
--   building → floor_plan → floor → home → rpi_device / fire_sensor / esp_node / baseline → incident → incident_occupancy_snapshot

-- =========================================
-- Extensions
-- =========================================
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- 건물 이름/주소 부분 문자열 검색 (gin_trgm_ops)

-- =========================================
-- building
-- =========================================
CREATE TABLE building (
    building_id     BIGSERIAL PRIMARY KEY,
    building_code   VARCHAR(50) NOT NULL UNIQUE,
    name            VARCHAR(200) NOT NULL,
    address         VARCHAR(500) NOT NULL,
    floor_count     INTEGER NOT NULL CHECK (floor_count > 0),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at      TIMESTAMPTZ
);
CREATE INDEX idx_building_name ON building USING gin (name gin_trgm_ops);
CREATE INDEX idx_building_address ON building USING gin (address gin_trgm_ops);

-- =========================================
-- floor_plan
-- =========================================
CREATE TABLE floor_plan (
    floor_plan_id   BIGSERIAL PRIMARY KEY,
    building_id     BIGINT NOT NULL REFERENCES building(building_id),
    category        VARCHAR(10) NOT NULL CHECK (category IN ('FLOOR', 'HOME')),
    type_code       VARCHAR(20) NOT NULL,
    s3_image_key    VARCHAR(500) NOT NULL,
    mongo_doc_id    VARCHAR(100),
    ocr_status      VARCHAR(30) NOT NULL
                      CHECK (ocr_status IN ('PENDING_UPLOAD', 'PROCESSING', 'DONE', 'FAILED')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_floor_plan_building_category_type
        UNIQUE (building_id, category, type_code)
);
CREATE INDEX idx_floor_plan_building ON floor_plan (building_id);
CREATE INDEX idx_floor_plan_category ON floor_plan (building_id, category);

-- =========================================
-- floor
-- =========================================
CREATE TABLE floor (
    building_id     BIGINT NOT NULL REFERENCES building(building_id) ON DELETE CASCADE,
    floor_number    INTEGER NOT NULL,
    floor_plan_id   BIGINT REFERENCES floor_plan(floor_plan_id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (building_id, floor_number)
);
CREATE INDEX idx_floor_plan_id ON floor (floor_plan_id);

-- =========================================
-- home
-- =========================================
CREATE TABLE home (
    home_id             VARCHAR(50) PRIMARY KEY,
    building_id         BIGINT NOT NULL REFERENCES building(building_id),
    floor_number        INTEGER NOT NULL,
    home_seq            INTEGER NOT NULL,
    home_number         VARCHAR(20) NOT NULL,
    home_plan_id        BIGINT REFERENCES floor_plan(floor_plan_id),
    floor_plan_zone_id  VARCHAR(50),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at          TIMESTAMPTZ,
    CONSTRAINT fk_home_floor FOREIGN KEY (building_id, floor_number)
        REFERENCES floor(building_id, floor_number),
    CONSTRAINT uq_home_building_floor_seq UNIQUE (building_id, floor_number, home_seq)
);
CREATE INDEX idx_home_building ON home (building_id);
CREATE INDEX idx_home_building_floor ON home (building_id, floor_number);
CREATE INDEX idx_home_plan_id ON home (home_plan_id);

-- =========================================
-- rpi_device
-- =========================================
CREATE TABLE rpi_device (
    rpi_device_id   VARCHAR(100) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL UNIQUE REFERENCES home(home_id),
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ
);

-- =========================================
-- fire_sensor
-- =========================================
CREATE TABLE fire_sensor (
    serial_number   VARCHAR(100) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL UNIQUE REFERENCES home(home_id),
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ
);

-- =========================================
-- esp_node
-- =========================================
CREATE TABLE esp_node (
    node_id         VARCHAR(50) PRIMARY KEY,
    home_id         VARCHAR(50) NOT NULL REFERENCES home(home_id),
    esp_num         INTEGER NOT NULL,
    x               NUMERIC(10, 4) NOT NULL,
    y               NUMERIC(10, 4) NOT NULL,
    registered_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at    TIMESTAMPTZ,
    CONSTRAINT uq_esp_node_home_num UNIQUE (home_id, esp_num)
);
CREATE INDEX idx_esp_node_home ON esp_node (home_id);

-- =========================================
-- baseline
-- =========================================
CREATE TABLE baseline (
    baseline_id                 BIGSERIAL PRIMARY KEY,
    home_id                     VARCHAR(50) NOT NULL REFERENCES home(home_id),
    baseline_version            INTEGER NOT NULL,
    session_id                  UUID NOT NULL,
    trigger_reason              VARCHAR(30) NOT NULL
                                  CHECK (trigger_reason IN ('INSTALL', 'MANUAL_RECALIBRATION')),
    status                      VARCHAR(20) NOT NULL
                                  CHECK (status IN ('ACTIVE', 'SUPERSEDED', 'FAILED')),
    n_links                     INTEGER NOT NULL,
    n_subcarriers               INTEGER NOT NULL,
    n_modes                     INTEGER NOT NULL,
    variance_explained          NUMERIC(6, 4),
    baseline_eigenvalue_count   INTEGER,
    mongo_doc_id                VARCHAR(100),
    calibrated_at               TIMESTAMPTZ,
    triggered_at                TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_baseline_home_version UNIQUE (home_id, baseline_version)
);
CREATE INDEX idx_baseline_home_status ON baseline (home_id, status);
-- 세대당 ACTIVE baseline은 단 1개만 존재
CREATE UNIQUE INDEX uq_baseline_active_home
    ON baseline (home_id) WHERE status = 'ACTIVE';

-- =========================================
-- incident
-- =========================================
CREATE TABLE incident (
    incident_id     BIGSERIAL PRIMARY KEY,
    building_id     BIGINT NOT NULL REFERENCES building(building_id),
    origin_home_id  VARCHAR(50) NOT NULL REFERENCES home(home_id),
    mode            VARCHAR(20) NOT NULL CHECK (mode IN ('FIRE', 'RESCUE')),
    status          VARCHAR(20) NOT NULL CHECK (status IN ('ACTIVE', 'CLOSED')),
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    ended_at        TIMESTAMPTZ,
    ended_by        VARCHAR(100),
    signal_loss     BOOLEAN NOT NULL DEFAULT FALSE
);
CREATE INDEX idx_incident_building_status ON incident (building_id, status);
CREATE INDEX idx_incident_status_started ON incident (status, started_at DESC);
CREATE INDEX idx_incident_origin_home ON incident (origin_home_id);
-- 건물당 ACTIVE incident 1개 보장 (FIRE/RESCUE 무관)
CREATE UNIQUE INDEX uq_incident_active_per_building
    ON incident (building_id) WHERE status = 'ACTIVE';

-- =========================================
-- incident_occupancy_snapshot
-- =========================================
CREATE TABLE incident_occupancy_snapshot (
    snapshot_id             BIGSERIAL PRIMARY KEY,
    incident_id             BIGINT NOT NULL REFERENCES incident(incident_id) ON DELETE CASCADE,
    home_id                 VARCHAR(50) NOT NULL REFERENCES home(home_id),
    snapshot_at             TIMESTAMPTZ NOT NULL,
    person_count            INTEGER NOT NULL,
    vital_status            VARCHAR(20) NOT NULL
                              CHECK (vital_status IN ('STABLE', 'WEAK', 'NONE', 'UNKNOWN')),
    person_positions        JSONB NOT NULL,
    alive_node_esp_nums     INTEGER[] NOT NULL
);
CREATE INDEX idx_snapshot_incident_home_time
    ON incident_occupancy_snapshot (incident_id, home_id, snapshot_at);
