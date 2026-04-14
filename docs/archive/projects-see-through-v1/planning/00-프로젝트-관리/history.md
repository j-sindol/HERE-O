# History

> **목적**: task 시작, 완료, 재오픈, 주요 수정 사항을 짧게 남긴다.

---

## 기록 규칙

- 한 줄로 간단히 쓴다.
- 상태는 `todo`, `in_progress`, `blocked`, `done`, `reopened` 중 하나를 쓴다.
- task 완료 시 대응 checklist 통과 여부를 함께 적는다.

---

## 이력

| 날짜 | 상태 | 대상 | 내용 | 다음 액션 |
|---|---|---|---|---|
| 2026-04-13 | done | 문서 체계 | `plan.md`, `task_1~6.md`, `checklist_1~6.md`, `history.md` 초안 생성 | Task 1 시작 |

---

## 템플릿

| 날짜 | 상태 | 대상 | 내용 | 다음 액션 |
|---|---|---|---|---|
| YYYY-MM-DD | in_progress | Task N | 작업 시작 | checklist_N 준비 |
| YYYY-MM-DD | done | Task N | checklist_N 통과 | Task N+1 시작 |
| YYYY-MM-DD | reopened | Task N | 성능 회귀 또는 요구사항 변경으로 재오픈 | 원인 분석 |
