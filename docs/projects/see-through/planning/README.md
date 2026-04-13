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

현재 see-through의 메인 방향은 `baseline/residual 기반 방 변화 탐지와 해석`이다.

- 핵심 메시지: 카메라처럼 보는 것이 아니라, 공간의 전파 지문이 평소와 얼마나 달라졌는지를 읽는다.
- 주력 서비스: `Restricted Room Integrity Monitoring`
- 확장 연구축: `RF Structural Prior`
- 시연 톤: `전술 침투`보다 `저시야 구조 지원`과 `공간 안전 보조`

즉, 제품 본체는 `변화 탐지`이고, 구조 파악은 `확장 연구`로 관리한다.

---

## 문서 구성

### 경계와 상위 전략

- [BOUNDARY.md](BOUNDARY.md)
- [STRATEGY_RESET.md](STRATEGY_RESET.md)
- [ISSUE.md](ISSUE.md)

### 기획 문서

- [SERVICE_VALUE_REVIEW.md](SERVICE_VALUE_REVIEW.md)
- [RF_STRUCTURAL_PRIOR.md](RF_STRUCTURAL_PRIOR.md)
- [01-기획/PRD.md](01-기획/PRD.md)
- [01-기획/사용자-스토리.md](01-기획/사용자-스토리.md)
- [01-기획/경쟁-분석.md](01-기획/경쟁-분석.md)
- [01-기획/팀-회의-안건서.md](01-기획/팀-회의-안건서.md)

### 설계, 개발, 테스트, 운영 문서

- `02-설계/`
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
2. [STRATEGY_RESET.md](STRATEGY_RESET.md)
3. [SERVICE_VALUE_REVIEW.md](SERVICE_VALUE_REVIEW.md)
4. [00-프로젝트-관리/plan.md](00-프로젝트-관리/plan.md)
5. [01-기획/PRD.md](01-기획/PRD.md)
