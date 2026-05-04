-- V5 incident_occupancy_snapshot (incident_id, home_id, snapshot_at DESC) 복합 인덱스
-- Refs: MR #96 리뷰 피드백
--
-- findLatestPerIncidentHome 쿼리 (DISTINCT ON + ORDER BY incident_id, home_id, snapshot_at DESC) 가
-- GET /incidents 호출마다 실행됨. incident 진행 시간이 길어질수록 테이블이 커지므로 index scan 보장 필요.
-- DISTINCT ON 절은 ORDER BY 앞쪽 컬럼 순서와 일치해야 해 ORDER BY 와 prefix 를 맞춤.

CREATE INDEX IF NOT EXISTS idx_ios_incident_home_snap
    ON incident_occupancy_snapshot (incident_id, home_id, snapshot_at DESC);
