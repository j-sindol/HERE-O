# Sprint 6 — ESP 좌표 0~1 정규화 마이그레이션 가이드

> Sprint 6 MR-4 ([S14P31A206-592](https://ssafy.atlassian.net/browse/S14P31A206-592)) 후속.
> 운영 DB 의 ESP 노드 좌표가 polygon 절대 좌표(예: x=4.5, y=1.4)로 저장된 경우,
> 새 정규화 좌표(0~1) 체계로 변환하기 위한 일회성 마이그레이션.
>
> - 작성일: 2026-05-18
> - 관련 티켓: [S14P31A206-596](https://ssafy.atlassian.net/browse/S14P31A206-596)
> - 코드 위치: `backend/src/main/kotlin/com/hereo/backend/migration/`

---

## 1. 왜 필요한가

| 시점 | ESP `x, y` 의미 |
|---|---|
| Sprint 5 이전 | HOME 도면 polygon 좌표계 (예: width=20, x=4.5) |
| Sprint 6 이후 | HOME 도면 컨테이너 기준 정규화 (0~1) |

FE 가 더 이상 polygon 좌표를 모르는 상태에서 ESP 점을 렌더하려면,
**좌표 자체를 0~1 로 미리 변환** 해두어야 한다. 신규 등록은 FE 가 정규화 좌표로 전송하므로 0~1 범위지만,
**기존 운영 DB 에 남아있는 ESP 노드는 이 스크립트로 한 번 정리**해야 한다.

---

## 2. 변환 공식

```
new_x = old_x / polygon.width
new_y = old_y / polygon.height
```

- `polygon` 은 해당 home 의 HOME plan 의 MongoDB `floor_plans` 문서.
- 결과는 [0, 1] 로 clamp.
- 이미 0~1 범위인 노드는 idempotent: **건너뜀**.

### 변환에 필요한 데이터 흐름

```
EspNode(home_id, esp_num, x, y)
   ↓ home_id
Home(home_plan_id)
   ↓ home_plan_id
FloorPlan(mongo_doc_id, category="HOME")
   ↓ mongo_doc_id
MongoDB floor_plans.polygonJson { width, height, ... }
```

---

## 3. 엔드포인트

```
POST /api/v1/admin/migrations/esp-coords-normalize?dryRun={true|false}
```

- **`local`, `dev` 프로파일에서만 빈 등록**. 운영(prod)에서는 404.
- `dryRun=true` (기본값): UPDATE 없이 시뮬레이션 결과만 응답.
- `dryRun=false`: 실제 UPDATE 수행 (`@Transactional` 한 번에).

### 응답 형식 (Report)

```json
{
  "totalNodes": 12,
  "updated": 8,
  "alreadyNormalized": 2,
  "skippedNoHomePlan": 1,
  "skippedNoPolygon": 1,
  "errors": [],
  "dryRun": true
}
```

| 필드 | 의미 |
|---|---|
| `totalNodes` | 전체 ESP 노드 수 |
| `updated` | 실제로 변환된(또는 dryRun 시 변환될) 노드 수 |
| `alreadyNormalized` | 이미 x, y 모두 0~1 → 변환 건너뜀 |
| `skippedNoHomePlan` | Home 에 home_plan_id 가 매핑 안 됨 → 변환 불가 |
| `skippedNoPolygon` | HOME plan 에 polygon (MongoDB) 가 없음 → 변환 불가 |
| `errors` | 예외 발생 노드 |

---

## 4. 운영 절차 (권장)

### Step 0. 사전 확인
- 운영 DB 백업 (`pg_dump`)
- 마이그레이션 코드가 머지된 deploy 가 dev 환경에 반영되어 있는지 확인
- `application-dev.yml` 의 active profile 에 `dev` 가 포함됐는지 확인

### Step 1. Dry-run 으로 시뮬레이션
```bash
curl -X POST 'https://dev.example.com/api/v1/admin/migrations/esp-coords-normalize?dryRun=true'
```
- 응답의 `updated` / `alreadyNormalized` / `skipped*` 합이 `totalNodes` 와 일치하는지 확인
- 로그에 `[update] homeId=... ({oldX}, {oldY}) / ({width}, {height}) → ({newX}, {newY})` 형식의 변환 내역이 찍힘
- 예상치 못한 skip 이 많다면 (예: `skippedNoPolygon` 이 0 이 아니어야 할 곳에서 큼) 원인 점검

### Step 2. 실제 마이그레이션
```bash
curl -X POST 'https://dev.example.com/api/v1/admin/migrations/esp-coords-normalize?dryRun=false'
```
- 단일 트랜잭션. 도중 실패 시 전부 롤백.
- 응답 `updated` 가 step 1 의 `updated` 와 동일해야 함.

### Step 3. 사후 검증
```sql
-- 정규화되지 않은 노드가 남았는지 확인 (0 행이어야 정상)
SELECT home_id, esp_num, x, y FROM esp_node WHERE x > 1.0 OR y > 1.0;

-- 데이터 분포 확인
SELECT
    COUNT(*) AS total,
    COUNT(*) FILTER (WHERE x BETWEEN 0 AND 1 AND y BETWEEN 0 AND 1) AS in_range,
    MAX(x) AS max_x,
    MAX(y) AS max_y
FROM esp_node;
```

### Step 4. 운영 반영 (선택)
- 운영 DB 도 같은 절차로 마이그레이션. `application-prod.yml` 의 active profile 에 일시적으로 `dev` 추가 후 호출 → 확인 → 원복.
- 또는 마이그레이션 후 컨트롤러를 제거하는 클린업 PR 진행.

---

## 5. 안전 장치

- `@Profile("local", "dev")` 로 운영 환경 노출 방지
- `dryRun=true` 가 기본값 (실수 방지)
- 이미 0~1 범위인 노드는 자동 스킵 (idempotent — 여러 번 실행해도 안전)
- 단일 `@Transactional`: 오류 시 전체 롤백
- 변환마다 INFO 로그로 변환 전/후 좌표 기록 → 사후 추적 가능

---

## 6. 알려진 한계

1. **polygon 이 없는 HOME plan 의 노드는 변환 불가**.
   - Sprint 6 부터는 HOME plan 에 polygon 이 없는 게 정상 (이미지만 사용).
   - 이런 노드는 신규 등록이므로 이미 0~1 일 가능성이 높음.
   - 여전히 절대 좌표인데 polygon 이 없다면 → **수동 보정 필요** (또는 데이터 reset).

2. **Polygon JSON 형식 변종**:
   - `{width, height, zones}` 형식: 직접 사용
   - GPU 원본 `{original_shape: [H, W, C], regions: [...]}`: H=shape[0], W=shape[1]
   - 둘 다 지원하나, 다른 형식이 추가되면 `EspCoordsNormalizeService.extractDimensions` 보완 필요.

3. **MongoDB 와 PostgreSQL 트랜잭션 분리**:
   - MongoDB 는 read-only 조회만 함. PostgreSQL UPDATE 만 트랜잭션.
   - 변환 도중 MongoDB 가 변경되어도 영향 없음.

---

## 7. 마이그레이션 완료 후 정리

- [ ] Step 2 까지 완료 후 보고
- [ ] (선택) `EspCoordsNormalizeController` / `EspCoordsNormalizeService` 클래스를 삭제하는 클린업 PR
  - 운영 환경에서 동일 작업이 다시 필요할 일이 없다면 코드 베이스에서 제거 권장
- [ ] 본 문서 `docs/` 에 그대로 보존 (변경 이력 추적)

---

## 8. 참고

- 관련 BE 코드: [backend/src/main/kotlin/com/hereo/backend/migration/](../backend/src/main/kotlin/com/hereo/backend/migration/)
- Sprint 6 계획서: [front/sprint6-plan.md](../front/sprint6-plan.md) (gitignored, 로컬용)
- Sprint 6 실행 계획: [front/sprint6-impl-plan.md](../front/sprint6-impl-plan.md) §8 미정/협의 사항
