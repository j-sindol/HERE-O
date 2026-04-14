# see-through planning docs

> **프로젝트명**: `see-through`  
> **문서 패키지명**: `planning`  
> **이전 문서 패키지명**: `semi_plan`  
> **참조 오픈소스**: `RuView`  
> **목적**: `see-through` 서비스 프로젝트의 기획, 설계, 테스트, 운영, 실행 계획 문서를 관리한다.

---

## 이 문서 패키지가 다루는 것

이 폴더는 `RuView 자체 설명서`가 아니다.  
이 폴더는 `RuView`를 기술 기반으로 참고하면서, `see-through`라는 별도 서비스 프로젝트를 어떻게 기획하고 검증할지 정리한 문서 패키지다.

즉, 현재 기준은 아래와 같다.

- `see-through`: 우리가 만들 프로젝트 이름
- `RuView`: 참조용 오픈소스와 기술 베이스
- `planning/`: see-through 프로젝트 문서 패키지

---

## 현재 방향

현재 see-through의 공식 기준은 `주거용 재난 대응 플랫폼` 방향의 `v2 문서 세트`다.

- 핵심 메시지: 카메라처럼 보는 것이 아니라, 공간의 전파 지문이 평소와 얼마나 달라졌는지를 읽는다.
- 제품 정의: `카메라 없이 공간의 전파 지문을 읽는 주거용 재난 대응 플랫폼`
- MVP 이벤트: `화재`
- 확장 연구축: `RF Structural Prior`
- 시연 톤: `전술 침투`보다 `재난 대응 보조`와 `공간 안전 지원`

즉, 제품 본체는 `변화 탐지`이고, 구조 파악은 `확장 연구`로 관리한다.

---

## 현재 공식 기준 문서

- [STRATEGY_RESET_v2.md](STRATEGY_RESET_v2.md)
- [01-기획/PRD_v2.md](01-기획/PRD_v2.md)
- [../progress/decisions.md](../progress/decisions.md)
- [../progress/phase3-4-화면설계-v2.md](../progress/phase3-4-화면설계-v2.md)
- [../progress/phase3-5-API명세-v2.md](../progress/phase3-5-API명세-v2.md)
- [../progress/phase3-6-데이터설계-v2.md](../progress/phase3-6-데이터설계-v2.md)
- [../archive/README.md](../archive/README.md)

`SERVICE_VALUE_REVIEW.md`, `01-기획/사용자-스토리.md`, `01-기획/경쟁-분석.md`, `01-기획/팀-회의-안건서.md`는 보조 검토 문서로 유지하며, 현재 공식 기준은 위 문서 세트를 따른다.

---

## 문서 구성

### 경계와 상위 전략

- [BOUNDARY.md](BOUNDARY.md)
- [STRATEGY_RESET_v2.md](STRATEGY_RESET_v2.md)
- [ISSUE.md](ISSUE.md)

### 기획 문서

- [SERVICE_VALUE_REVIEW.md](SERVICE_VALUE_REVIEW.md)
- [RF_STRUCTURAL_PRIOR.md](RF_STRUCTURAL_PRIOR.md)
- [01-기획/PRD_v2.md](01-기획/PRD_v2.md)
- [01-기획/사용자-스토리.md](01-기획/사용자-스토리.md)
- [01-기획/경쟁-분석.md](01-기획/경쟁-분석.md)
- [01-기획/팀-회의-안건서.md](01-기획/팀-회의-안건서.md)

### 설계, 개발, 테스트, 운영 문서

- [02-설계/README.md](02-설계/README.md)
- `03-개발/`
- `04-테스트/`
- `05-배포-운영/`

### 프로젝트 관리 문서

- [00-프로젝트-관리/plan.md](00-프로젝트-관리/plan.md)
- [00-프로젝트-관리/history.md](00-프로젝트-관리/history.md)
- `00-프로젝트-관리/task_[number].md`
- `00-프로젝트-관리/checklist_[number].md`

---

## 함께 보는 문서

- 진행 기록과 의사결정 로그: [../progress/README.md](../progress/README.md)
- 결정 기록: [../progress/decisions.md](../progress/decisions.md)
- 하드웨어 및 장비 메모: [../progress/hardware-purchase-list.md](../progress/hardware-purchase-list.md)

---

## 먼저 읽을 순서

1. [BOUNDARY.md](BOUNDARY.md)
2. [STRATEGY_RESET_v2.md](STRATEGY_RESET_v2.md)
3. [../progress/decisions.md](../progress/decisions.md)
4. [00-프로젝트-관리/plan.md](00-프로젝트-관리/plan.md)
5. [01-기획/PRD_v2.md](01-기획/PRD_v2.md)
