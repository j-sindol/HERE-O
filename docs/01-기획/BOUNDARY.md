# see-through / RuView / planning boundary

> **목적**: `see-through`, `RuView`, `planning`을 서로 다른 레이어로 분리해 문서와 발표 메시지가 섞이지 않도록 한다.

---

## 기본 정의

### see-through

`see-through`는 현재 기획 중인 서비스 프로젝트 이름이다.

- 고객 문제
- 가치 제안
- MVP
- 시연 메시지
- 제품 방향

이런 항목은 모두 기본적으로 `see-through` 레이어다.

### RuView

`RuView`는 참조용 오픈소스이자 기술 기반이다.

- CSI 처리 구조 참고
- 실험 구현 참고
- 기술 검증 기반

즉, `RuView`는 제품 이름이 아니라 `기술 레퍼런스`다.

### planning

`planning`은 `see-through` 프로젝트 문서를 모아둔 패키지다.  
이전 이름은 `semi_plan`이었고, 현재는 `docs/01-기획/` 등 `docs/` 하위 번호 폴더 구조로 관리한다 (2026-04-14 평탄화).

즉, 아래처럼 이해하면 된다.

- `see-through`: 프로젝트
- `RuView`: 참조 오픈소스
- `planning`: 프로젝트 문서 패키지

---

## 문서에서 어떤 이름을 써야 하는가

### `see-through`를 써야 하는 경우

- 서비스 가치 설명
- 고객 문제 설명
- MVP 정의
- 시연 시나리오 설명
- 운영 흐름 설명

예시:

- `see-through는 제한된 공간의 상태 무결성을 해석하는 서비스 프로젝트다`
- `see-through의 1차 목표는 baseline/residual 기반 변화 탐지다`

### `RuView`를 써야 하는 경우

- 오픈소스 출처 설명
- 기술 레퍼런스 설명
- CSI 수집/처리 구조 참고 설명

예시:

- `RuView 오픈소스를 참조해 CSI 수집 구조를 검토한다`
- `RuView는 see-through의 기술 기반 참고 대상이다`

### `planning`을 써야 하는 경우

- 문서 구조 설명
- 계획 문서 관리
- task, checklist, history 운영

예시:

- `planning 문서군을 단계별로 정리한다`
- `planning 안의 PRD와 전략 문서를 먼저 읽는다`

---

## 금지하거나 주의할 표현

### 피해야 할 표현

- `RuView가 곧 서비스다`
- `RuView를 서비스명처럼 사용한다`
- `planning을 제품 브랜드처럼 사용한다`

### 권장 표현

- `see-through는 RuView를 참조하는 서비스 프로젝트다`
- `RuView는 참조용 오픈소스다`
- `planning은 see-through 프로젝트 문서 패키지다`

---

## 현재 기준 한 줄 정리

> `see-through`는 프로젝트 이름이다.  
> `RuView`는 참조용 오픈소스다.  
> `planning`은 see-through 프로젝트 문서를 관리하는 패키지다.
