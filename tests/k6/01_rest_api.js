/**
 * 시나리오 1: REST API 처리량 측정
 *
 * 테스트 이유:
 *   - 단일 EC2에서 현재 코드가 동시 사용자 증가에 어떻게 반응하는지 측정
 *   - 병목 B4(HikariCP pool 10개), C4(N+1 쿼리) 발현 지점 확인
 *
 * 테스트 대상 API와 선정 이유:
 *   1. GET /buildings             - 빌딩 목록, GIN 인덱스 탐색 (202개)
 *   2. GET /buildings?query=xxx   - 텍스트 검색, GIN trgm 인덱스 실제 탐색
 *   3. GET /buildings/{id}        - 상세: home 90개 + ESP 630개 JOIN (C4 유발)
 *   4. GET /incidents             - 인시던트 목록 (233개, 필터)
 *
 * 제외 이유:
 *   - GET /incidents/{id}: 97,200개 스냅샷 로드 → OOM 위험, 05_incident_detail.js로 분리
 *   - POST/DELETE 계열: side effect 있어 반복 테스트 불가
 *   - GET /floor-plans, /baseline: 목 데이터 없음
 *
 * 실행:
 *   k6 run 01_rest_api.js
 */
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Trend, Rate } from 'k6/metrics';
import { API_BASE, BUILDING_ID, THRESHOLDS } from './config.js';

const buildingListLatency   = new Trend('building_list_latency', true);
const buildingSearchLatency = new Trend('building_search_latency', true);
const buildingDetailLatency = new Trend('building_detail_latency', true);
const incidentListLatency   = new Trend('incident_list_latency', true);
const errorRate = new Rate('error_rate');

export const options = {
  stages: [
    { duration: '1m', target: 50  },
    { duration: '3m', target: 100 },
    { duration: '2m', target: 200 },
    { duration: '3m', target: 200 },
    { duration: '1m', target: 0   },
  ],
  thresholds: {
    ...THRESHOLDS,
    'building_list_latency':   ['p(95)<1000'],
    'building_search_latency': ['p(95)<1000'],
    'building_detail_latency': ['p(95)<2000'],
    'incident_list_latency':   ['p(95)<1500'],
  },
};

const SEARCH_QUERIES = ['래미안', '자이', '힐스테이트', '아이파크', '푸르지오'];

export default function () {
  const headers = { 'Content-Type': 'application/json' };

  // 1. 빌딩 목록 전체 조회 (GIN 인덱스, 202개)
  const listRes = http.get(`${API_BASE}/buildings?page=0&size=20`, { headers });
  buildingListLatency.add(listRes.timings.duration);
  errorRate.add(listRes.status !== 200);
  check(listRes, { 'buildings list 200': (r) => r.status === 200 });

  sleep(0.3);

  // 2. 빌딩 텍스트 검색 (GIN trgm 인덱스 실제 탐색)
  //    관리자가 건물명으로 검색하는 실제 사용 패턴
  //    한글 쿼리는 반드시 encodeURIComponent로 URL 인코딩
  const query = SEARCH_QUERIES[Math.floor(Math.random() * SEARCH_QUERIES.length)];
  const searchRes = http.get(`${API_BASE}/buildings?query=${encodeURIComponent(query)}&page=0&size=20`, { headers });
  buildingSearchLatency.add(searchRes.timings.duration);
  errorRate.add(searchRes.status !== 200);
  check(searchRes, { 'buildings search 200': (r) => r.status === 200 });

  sleep(0.3);

  // 3. 빌딩 상세 조회
  //    building_id=70: 90개 홈 × 7 ESP(630개) JOIN — C4 N+1 쿼리 유발
  const detailRes = http.get(`${API_BASE}/buildings/${BUILDING_ID}`, { headers });
  buildingDetailLatency.add(detailRes.timings.duration);
  errorRate.add(detailRes.status !== 200);
  check(detailRes, { 'building detail 200': (r) => r.status === 200 });

  sleep(0.3);

  // 4. 인시던트 목록 조회 (233개)
  const incRes = http.get(`${API_BASE}/incidents?page=0&size=20`, { headers });
  incidentListLatency.add(incRes.timings.duration);
  errorRate.add(incRes.status !== 200);
  check(incRes, { 'incidents list 200': (r) => r.status === 200 });

  sleep(0.5);
}

export function handleSummary(data) {
  return {
    '../results/before/01_rest_api_v3_summary.json': JSON.stringify(data, null, 2),
  };
}
