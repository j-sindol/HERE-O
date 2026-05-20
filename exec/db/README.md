# DB 덤프 / 복원 가이드

> S14P31A206 — HERE:O
> 이 폴더에는 **DB 덤프 파일 최신본**을 보관합니다.
> 실제 데이터는 운영 서버(EC2) 컨테이너 내부에 있으므로 아래 절차로 덤프 후 이 폴더에 추가합니다.

---

## 대상 DB

| DB | 버전 | 컨테이너(예) | 계정(로컬 기본) |
|---|---|---|---|
| PostgreSQL | 16 | `postgres` | `hereo` / `hereo` (운영은 CI/CD 변수) |
| MongoDB | 7 | `mongo` | `hereo` / `hereo` (authSource=admin) |

> PostgreSQL이 핵심 데이터입니다. MongoDB는 현재 미사용(폴리곤이 RMQ 메시지로 이전)이나 하위호환 위해 함께 덤프해 둘 수 있습니다.
> 실제 컨테이너명은 서버에서 `docker ps`로 확인하세요.

---

## 1. 덤프 (운영 EC2에서)

```bash
ssh ubuntu@k14a206.p.ssafy.io
cd ~/app

# PostgreSQL — 평문 SQL 덤프
docker exec postgres pg_dump -U hereo -d hereo > hereo_pg_$(date +%Y%m%d).sql

# (선택) MongoDB — archive 포맷
docker exec mongo mongodump \
  --username hereo --password '<MONGO_PASSWORD>' --authenticationDatabase admin \
  --db hereo --archive > hereo_mongo_$(date +%Y%m%d).archive
```

## 2. 로컬로 가져와 이 폴더에 추가

```bash
# 로컬 PC에서
scp ubuntu@k14a206.p.ssafy.io:~/app/hereo_pg_*.sql      exec/db/
scp ubuntu@k14a206.p.ssafy.io:~/app/hereo_mongo_*.archive exec/db/   # 선택
```

## 3. 복원 (새 환경)

```bash
# 로컬 인프라 기동
docker compose -f docker-compose.local.yml up -d

# PostgreSQL 복원
docker exec -i postgres psql -U hereo -d hereo < exec/db/hereo_pg_YYYYMMDD.sql

# (선택) MongoDB 복원
docker exec -i mongo mongorestore \
  --username hereo --password 'hereo' --authenticationDatabase admin \
  --archive < exec/db/hereo_mongo_YYYYMMDD.archive
```

> 빈 환경은 백엔드 기동 시 **Flyway 마이그레이션(V1~V5)** 으로 스키마가 자동 생성됩니다.
> 덤프 복원은 "데이터까지" 옮길 때 사용합니다. 스키마만 필요하면 마이그레이션만으로 충분합니다.

---

## 보관 파일 (현재 커밋된 덤프)

- **`hereo_pg_20260521.sql`** — PostgreSQL 부분 덤프 (`--inserts`, FK 정합성 유지)
  - **도면이 등록된 건물 6개 + 연관 데이터만** 추출 (운영 DB 전체는 snapshot 340만 row로 과대 → 시연/평가용으로 축소)
  - 포함 건물: `5`(한강 아파트 1단지), `8`(서초 주상복합 4단지), `10`(용산 아파트 6단지), `55`(ㅎㅇ123), `207`(싸피아파트 101동), `208`(멀티캠퍼스 역삼 — 시연 대상)
  - row 수: building 6 · floor 36 · home 124 · floor_plan 39 · esp_node 189 · fire_sensor 62 · rpi_device 64 · incident 25 · incident_occupancy_snapshot 797
  - 복원: `docker exec -i postgres psql -U hereo -d hereo < exec/db/hereo_pg_20260521.sql`
- **MongoDB**: 현재 미사용(폴리곤 데이터가 PostgreSQL `floor_plan` 및 RMQ 메시지로 이전)이라 덤프 미포함.

> 전체 데이터가 필요하면 위 §1 절차로 운영 DB에서 전체 `pg_dump`를 다시 뜨면 됩니다.
