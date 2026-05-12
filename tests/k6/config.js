export const BASE_URL = __ENV.BASE_URL || 'https://k14a206.p.ssafy.io';
export const WS_URL   = __ENV.WS_URL   || 'wss://k14a206.p.ssafy.io/ws';
export const API_BASE = `${BASE_URL}/api/v1`;

// 테스트에 사용할 실제 buildingId (서버에 존재하는 값으로 변경)
// LT 빌딩: 90홈 × 7ESP, 빌딩 상세 조회 부하 현실화
export const BUILDING_ID  = __ENV.BUILDING_ID  || '70';
// LT FIRE incident: 97,200개 스냅샷 (90홈 × 3시간) — C5 병목 테스트용
export const INCIDENT_ID  = __ENV.INCIDENT_ID  || '256';
export const HOME_ID      = __ENV.HOME_ID      || 'home-001';

export const THRESHOLDS = {
  http_req_duration: ['p(95)<2000', 'p(99)<5000'],
  http_req_failed:   ['rate<0.05'],
};
