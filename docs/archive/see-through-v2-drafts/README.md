# see-through v2 rewrite drafts

> 목적: 팀 공유 기획 문서 `docs/projects/see-through/`를 직접 수정하지 않고, v2 기준 재작성 초안을 별도 패키지로 관리한다.

---

## 공식 기준 문서

- `docs/projects/see-through/planning/STRATEGY_RESET_v2.md`
- `docs/projects/see-through/planning/01-기획/PRD_v2.md`
- `docs/projects/see-through/progress/decisions.md`
- `docs/projects/see-through/progress/phase3-4-화면설계-v2.md`
- `docs/projects/see-through/progress/phase3-5-API명세-v2.md`
- `docs/projects/see-through/progress/phase3-6-데이터설계-v2.md`

---

## 포함된 재작성 초안

| 공유 문서 대상 | 초안 위치 | 비고 |
|---|---|---|
| `planning/SERVICE_VALUE_REVIEW.md` | `planning/SERVICE_VALUE_REVIEW.md` | 서비스 가치 재정렬 |
| `planning/ISSUE.md` | `planning/ISSUE.md` | v2 기준 열린 이슈 재정리 |
| `planning/01-기획/경쟁-분석.md` | `planning/01-기획/경쟁-분석.md` | 경쟁 구도 재정의 |
| `planning/01-기획/사용자-스토리.md` | `planning/01-기획/사용자-스토리.md` | 소방관 중심 유저 스토리 |
| `planning/01-기획/팀-회의-안건서.md` | `planning/01-기획/팀-회의-안건서.md` | 팀 정렬용 안건 재작성 |
| `planning/02-설계/기능-명세서.md` | `planning/02-설계/기능-명세서.md` | F1~F10 v2 정렬 |
| `planning/02-설계/아키텍처.md` | `planning/02-설계/아키텍처.md` | 실제 모노레포 구조 반영 |
| `planning/04-테스트/테스트-계획서.md` | `planning/04-테스트/테스트-계획서.md` | KPI 재정렬 |
| `planning/04-테스트/테스트-케이스.md` | `planning/04-테스트/테스트-케이스.md` | 테스트 케이스 재작성 |
| `planning/03-개발/환경-설정.md` | `planning/03-개발/환경-설정.md` | 모노레포 환경 기준 정리 |
| `planning/05-배포-운영/배포-가이드.md` | `planning/05-배포-운영/배포-가이드.md` | MVP 배포 가이드 재작성 |
| `planning/05-배포-운영/운영-매뉴얼.md` | `planning/05-배포-운영/운영-매뉴얼.md` | 운영 플로우 재작성 |
| `progress/phase3-3-사용자스토리.md` | `progress/phase3-3-사용자스토리.md` | progress용 요약 초안 |
| `progress/phase3-7-경쟁분석.md` | `progress/phase3-7-경쟁분석.md` | progress용 요약 초안 |
| `progress/phase5-1-테스트계획.md` | `progress/phase5-1-테스트계획.md` | progress용 요약 초안 |
| `progress/phase5-2-테스트케이스.md` | `progress/phase5-2-테스트케이스.md` | progress용 요약 초안 |
| `progress/phase4-3-환경설정.md` | `progress/phase4-3-환경설정.md` | progress용 요약 초안 |
| `progress/phase5-3-배포가이드.md` | `progress/phase5-3-배포가이드.md` | progress용 요약 초안 |
| `progress/phase5-4-운영매뉴얼.md` | `progress/phase5-4-운영매뉴얼.md` | progress용 요약 초안 |

---

## 적용 원칙

- 이 초안은 `주거용 재난 대응 플랫폼` 방향과 D10~D20 의사결정만 따른다.
- superseded 된 v1 문서는 기준으로 사용하지 않는다.
- 깨진 인코딩, `Secure Space Twin`, `Observatory`, `BPM`, `person_id`, 구형 API 같은 legacy 요소는 제거한다.
- 팀 합의 후 사람이 공유 문서에 반영하는 것을 전제로 한다.

---

## 현재 역할 (diff 대조용 보존)

- 본 초안 패키지는 팀 공유 본체(`docs/projects/see-through/planning/` 및 `progress/`)에 이미 일부 반영되었다.
- 이후에는 **본체 수정 시점의 v2 원안 스냅샷**으로서 diff 대조 및 근거 추적 용도로 보존한다.
- 본체에만 반영하면 충분한 수정은 초안을 재수정하지 않는다. (초안은 고정 스냅샷)
- 본체와의 분기·회귀가 필요해질 때만 이 패키지를 다시 연다.
