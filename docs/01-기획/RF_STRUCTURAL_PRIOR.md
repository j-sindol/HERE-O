# RF Structural Prior Research Memo

> **작성일**: 2026-04-13  
> **문서 레이어**: `planning` 안에서 관리되는 서비스 프로젝트 연구 메모  
> **활용 오픈소스**: `RuView`  
> **문서 상태**: 제품 확정안이 아닌 `상위 연구 가설`  
> **관련 문서**: [STRATEGY_RESET.md](STRATEGY_RESET.md), [SERVICE_VALUE_REVIEW.md](SERVICE_VALUE_REVIEW.md), [01-기획/PRD.md](01-기획/PRD.md)

---

## 1. 이 메모가 필요한 이유

현재 본 서비스 프로젝트의 가장 합리적인 중심축은 `평소 상태 대비 변화 탐지`다.  
이 방향은 제한 구역, 서버실, 연구실, 보관실처럼 `baseline`을 안정적으로 학습할 수 있는 공간에서는 매우 설득력이 있다.

하지만 재난 구조나 저시야 구조 지원으로 시연을 넓히려는 순간 한 가지 문제가 생긴다.

- 재난 상황에서는 기존 baseline이 깨질 수 있다.
- 붕괴, 연기, 증기, 가림이 심하면 단순 변화량만으로는 설명이 부족할 수 있다.
- 따라서 `현재 상태가 평소와 다르다`를 넘어서 `대략 어떤 구조적 특성이 남아 있는가`를 추정하는 보조 모델이 필요해진다.

이 문서는 그 보조 모델을 `RF Structural Prior`라는 이름으로 정리한다.

---

## 2. 한 줄 정의

`RF Structural Prior`는 공실 상태에서 수집한 WiFi CSI와 반복 관측 데이터를 바탕으로, 공간 내부의 벽/개구부/강한 반사체/조밀 장애물 분포를 거칠게 추정하는 구조 사전정보다.

핵심은 `정밀 3D 복원`이 아니라 `거친 구조 힌트`다.

---

## 3. 핵심 판단

### 가능한 것

- `wall likelihood map`
- `opening or doorway candidate`
- `dominant reflector map`
- `dense obstruction probability map`
- `room type or layout class`
- `평시 구조 prior + 현재 residual` 결합

### 어려운 것

- 정확한 floor plan 자동 복원
- 벽 두께와 재질의 정밀 추정
- 자유 형상 내부 구조 복원
- 붕괴 이후 잔해 구조의 정밀 재구성
- 처음 보는 공간에서 zero-shot 구조 복원

정리하면, 이 연구축은 `공간의 대략적 구조를 추정하는 보조 레이어`로는 의미가 있지만, `카메라 같은 내부 지도 복원`을 목표로 잡으면 무리다.

---

## 4. 왜 완전히 불가능한 이야기는 아닌가

기본 물리 직관은 분명하다.

- WiFi CSI는 단순히 직진 신호만 보는 것이 아니라, 벽, 바닥, 천장, 가구, 사람, 금속체에서 반사되고 굴절되고 지연된 다중 경로의 합을 읽는다.
- 따라서 공실 상태에서도 공간 구조는 CSI에 흔적을 남긴다.
- 문제는 그 흔적이 직접적인 사진 형태가 아니라 `간접적이고 얽혀 있는 전파 서명`이라는 점이다.

즉, 구조 정보는 `없다`가 아니라 `직접 읽기 어렵다`에 가깝다.

그래서 이 문제는 보통 다음 조건이 붙을 때 현실성이 생긴다.

- 다중 링크
- 다중 안테나
- 다중 채널
- 반복 관측
- 이동 또는 다양한 시점
- 구조 priors
- 학습 기반 보정

결론적으로 `10초 calibration 1번`으로 방 구조를 꽤 정확히 뽑는 것은 어렵지만, `공실 반복 수집 + 추가 학습`으로 거친 구조 prior를 추정하는 것은 연구 가치가 충분하다.

---

## 5. 서비스 프로젝트 안에서의 위치

이 연구축은 현재 서비스 중심축을 대체하지 않는다.

### 유지되는 메인 축

- baseline/residual 기반 변화 탐지
- room fingerprint
- restricted room integrity monitoring
- no-camera occupancy and anomaly interpretation

### 새로 붙는 연구 축

- empty-room CSI 기반 coarse structure prior estimation
- 구조 prior와 현재 residual 결합
- 저시야 구조 지원 시나리오에서 설명력 보강

따라서 구조 prior는 `메인 서비스`가 아니라 `설명력과 시연 범위를 넓히는 상위 기술 옵션`으로 보는 것이 맞다.

---

## 6. 추천 문제 정의

가장 합리적인 문제 정의는 아래와 같다.

`본 서비스는 WiFi CSI로 완전한 내부 지도를 복원하려는 것이 아니라, 공실 상태에서 학습한 RF structural prior와 현재 residual을 결합해 공간의 점유, 막힘 후보, 이상 구역을 추정한다.`

이 문장은 다음을 동시에 만족한다.

- 기존 서비스 기획과 충돌하지 않는다.
- 과장된 through-wall camera 서사를 피한다.
- 구조 지원 시연을 완전히 버리지 않는다.
- 학습 기반 연구 확장 가능성을 남긴다.

---

## 7. 모델 학습 방향

### 입력

- CSI tensor: `time x link x antenna x subcarrier`
- calibration metadata
- node placement metadata
- channel metadata
- environment metadata: 온도, 습도, noise floor, 채널 혼잡도
- optional sensor context: door sensor, mmWave, IMU, power event

### 출력

- coarse occupancy grid
- wall likelihood heatmap
- opening candidate map
- obstruction probability map
- layout class
- confidence score

### 추천 모델 전략

1. `1단계`
   physics-informed feature extraction

   amplitude, phase difference, phase sanitization, delay-like proxy, link stability, channel diversity 같은 전처리 특징을 먼저 만든다.

2. `2단계`
   supervised or weakly supervised map prediction

   방의 대략적 레이아웃 라벨, 개구부 위치 라벨, 장애물 밀집 구역 라벨을 예측한다.

3. `3단계`
   domain adaptation

   방 종류, 재질, 배치가 바뀔 때 성능이 크게 무너지므로 cross-room 일반화를 위한 adaptation이 필요하다.

4. `4단계`
   prior + residual fusion

   평시 구조 prior와 현재 residual을 결합해 구조 변화인지, 일시적 활동인지, 환경 drift인지 분리한다.

### 권장 학습 순서

가장 현실적인 순서는 아래와 같다.

1. `역문제를 바로 end-to-end로 풀지 않는다.`

   raw CSI에서 바로 정밀 구조 맵을 생성하려는 접근은 데이터 요구량이 크고 설명력이 약하다.  
   초반에는 `물리 기반 특징 -> 거친 중간 표현 -> coarse map` 순서가 더 안전하다.

2. `중간 표현을 먼저 만든다.`

   권장 중간 표현은 아래와 같다.

   - RTI 스타일 attenuation image
   - link-wise anomaly map
   - delay-like proxy map
   - channel diversity heatmap
   - temporal stability map

   즉, 구조 prior 문제를 `raw CSI -> map`으로 바로 두지 말고 `raw CSI -> intermediate field -> coarse structure map`으로 푸는 편이 더 현실적이다.

3. `라벨은 coarse하게 시작한다.`

   초반 라벨은 `벽`, `문`, `큰 장애물`, `구역 연결성` 정도면 충분하다.  
   처음부터 정밀 CAD 레벨 라벨을 만들면 데이터 수집 비용이 너무 커진다.

4. `scene generalization을 별도 문제로 다룬다.`

   구조 prior 모델은 거의 확실하게 scene bias를 강하게 탄다.  
   따라서 일반화는 모델 성능의 부산물이 아니라 `명시적 과제`로 두는 것이 맞다.

### 추천 모델 계열

#### A. 가장 추천

`physics-informed + weak supervision + coarse map prediction`

- 장점: 데이터 효율이 상대적으로 좋다.
- 장점: 왜 이런 맵이 나왔는지 설명하기 쉽다.
- 장점: 제품 메시지와 충돌이 적다.
- 단점: wow는 상대적으로 약하다.

이 경로는 현재 서비스 프로젝트와 가장 잘 맞는다.

#### B. 조건부 추천

`RTI/attenuation image 생성 후 CNN or U-Net 계열 후처리`

- 장점: 기존 RTI 문헌과 연결이 쉽다.
- 장점: 구조 후보를 heatmap 형태로 보여주기 좋다.
- 단점: node geometry와 환경에 매우 민감할 수 있다.

이 경로는 `coarse map` 시연에는 적합하다.

#### C. 연구용으로만 추천

`multimodal generative model`

- 예: CSI와 카메라 또는 depth를 paired data로 학습해 scene prior를 복원
- 장점: 시연 wow가 크다.
- 단점: paired dataset 비용이 매우 크다.
- 단점: 센서 배치 의존성이 강하다.
- 단점: cross-scene 일반화가 특히 어렵다.

이 경로는 논문 데모로는 매력적이지만, 현재 제품 축으로 바로 연결하기에는 부담이 크다.

### 비추천 시작점

- 처음부터 `정밀 floor plan reconstruction`
- 처음부터 `3D reconstruction`
- 처음부터 `재질 분류 + 형상 복원` 동시 학습
- 처음부터 `zero-shot unseen room generalization`

이 방향은 학습 문제를 너무 크게 잡아서, 결과가 나와도 실제 서비스 메시지로 연결되기 어렵다.

---

## 8. 가능성 분석

### 가능성이 높은 것

#### 1. 학습된 공간에서의 zone occupancy and anomaly interpretation

가능성: `높음`

- 가장 많은 문헌이 이미 사람 위치, 활동, 변화 해석에 가까운 문제에서 성과를 보인다.
- 본 서비스 프로젝트의 baseline/residual 구조와도 가장 잘 맞는다.

#### 2. 공실 반복 수집 기반 obstruction candidate detection

가능성: `중간 이상`

- 큰 장애물 추가/제거, 문 열림/닫힘, 파티션 이동 같은 변화는 구조 prior와 residual 결합으로 접근할 수 있다.
- 다만 `큰 구조 변화`는 잡아도 `정밀 형상`은 어렵다.

#### 3. opening candidate and connectivity hint

가능성: `중간`

- 개구부는 전파 연결성과 dominant path 차이를 만들어낼 수 있어 후보 탐지 대상으로는 의미가 있다.
- 대신 문틀 수준 위치 정밀도까지 기대하면 안 된다.

### 가능성이 중간인 것

#### 4. layout class prediction

가능성: `중간`

- 사각형 방, 복도형 방, 개구부가 많은 방, 금속 밀집 방 같은 `클래스 수준` 분류는 충분히 시도할 만하다.
- 하지만 room-specific signature를 과도하게 학습하면 일반화가 급격히 약해질 수 있다.

#### 5. seen-room family에서의 wall likelihood map

가능성: `중간`

- 비슷한 구조군에서 wall probability를 추정하는 것은 가능성이 있다.
- 다만 이것도 `확률 지도`이지 `복원된 벽면`이 아니다.

### 가능성이 낮은 것

#### 6. unseen room zero-shot structure inference

가능성: `낮음`

- 활동 인식처럼 더 쉬운 문제도 cross-scene generalization이 어렵다는 문헌이 많다.
- 구조 추정은 활동 인식보다 더 심한 domain shift를 겪을 가능성이 높다.

#### 7. 정밀 floor plan reconstruction

가능성: `낮음`

- 대역폭, 안테나 수, 배치 민감도, 다중 경로의 비식별성 때문에 commodity WiFi CSI만으로는 부담이 크다.

#### 8. 붕괴 후 잔해 구조 정밀 복원

가능성: `매우 낮음`

- 재난 붕괴는 구조가 크게 바뀌고 산란체가 복잡해지기 때문에 모델 안정성이 급격히 낮아질 가능성이 높다.
- 이 경우 구조 prior는 `정밀 재구성`보다 `막힘 후보`나 `잔류자 후보 구역` 제공 쪽이 더 현실적이다.

### 현재 기준 최종 판단

가장 유망한 목표는 아래다.

- `trained-room coarse structure prior`
- `opening / obstruction candidate map`
- `prior + residual 기반 anomaly 해석`
- `confidence-aware 안전 보조 출력`

반대로 아래는 장기 연구로 남기는 것이 맞다.

- `precise room reconstruction`
- `material + thickness inference`
- `post-collapse geometry reconstruction`

---

## 9. 문헌 기반 해석 포인트

이 문서의 학습 방향 판단은 아래 흐름을 따른다.

1. `RTI 계열`
   전파 변화를 공간 이미지로 재구성하는 접근은 이미 존재하지만, 본질적으로 ill-posed inverse problem이며 정규화와 모델링이 중요하다.

2. `Adaptive RTI 계열`
   환경 변화에 따라 공간 모델을 unlabeled data로 점진적으로 보정하는 접근은 현실적이다.

3. `Multipath-assisted localization / Channel-SLAM 계열`
   multipath를 virtual transmitter처럼 활용해 구조 정보를 간접적으로 쓰는 방향은 분명 가능성이 있다.

4. `Deep learning scene recovery 계열`
   학습으로 가려진 장면이나 구조 힌트를 추정하는 공격적 접근도 가능하지만, 센서 배치, paired dataset, scene bias 의존성이 크다.

5. `Cross-scene adaptation 계열`
   더 쉬운 활동 인식 문제도 장면 전이가 어렵기 때문에, 구조 추정은 domain adaptation을 전제로 보는 것이 합리적이다.

---

## 10. 데이터셋 전략

### 필요한 데이터

- 공실 상태의 반복 CSI
- 노드 배치가 다른 공실 CSI
- 방 구조 라벨
- 벽, 문, 큰 가구 위치 라벨
- 환경 변화 라벨
- 사람 유무와 이동 라벨
- 부분 가림, 연기, 증기, 저시야 조건 메모

### 최소 데이터 수집 단위

- 동일 방에서 여러 시간대 공실 수집
- 동일 방에서 배치 변경 수집
- 구조가 다른 여러 방 수집
- 문 열림/닫힘, 파티션 이동, 큰 장애물 추가/제거 수집

### 현실적인 라벨 수준

- 정밀 CAD 수준 라벨은 초기 단계에서 과하다.
- 초반에는 `벽 후보`, `개구부 후보`, `큰 장애물 후보`, `레이아웃 클래스` 수준의 거친 라벨이 더 현실적이다.

### 데이터 확장 전략

- 시뮬레이션 기반 pretraining
- 실제 공간 소량 데이터로 fine-tuning
- domain adaptation
- self-supervised contrastive pretraining

---

## 11. POC와 MVP에서의 범위

### POC에서 포함할 것

- 공실 구조 prior 생성 가능성 검증
- 구조 prior와 residual 결합 시 설명력 증가 여부 검증
- opening candidate, obstruction candidate 수준의 거친 맵 생성
- confidence score를 포함한 보수적 출력

### MVP에서 제외할 것

- floor plan 자동 생성
- 3D scene reconstruction
- 재질명 자동 분류
- 붕괴 잔해 정밀 지도화
- 사람의 자세나 신원 추정
- 처음 보는 공간 zero-shot 구조 복원

초기 제품 메시지는 어디까지나 `이상 탐지와 상태 해석`이어야 한다.

---

## 12. 실험 설계

### 실험 1. 공실 구조 prior 생성 가능성

- 목적: 공실 CSI만으로 구조 힌트를 만들 수 있는지 확인
- 입력: 반복 공실 CSI
- 출력: wall/opening/obstruction candidate map
- 평가지표: IoU, top-k opening hit rate, calibration repeatability

### 실험 2. cross-room 일반화

- 목적: 한 방에서 학습한 모델이 다른 방에서도 어느 정도 버티는지 확인
- 입력: 서로 다른 구조의 방 데이터
- 평가지표: unseen room 성능 저하율

### 실험 3. prior + residual 결합 효과

- 목적: 구조 prior가 실제 anomaly 해석을 개선하는지 확인
- 비교군:
  - residual only
  - prior only
  - prior + residual
- 평가지표: false positive, false negative, operator explanation score

### 실험 4. 저시야 구조 지원 시나리오

- 목적: 연기, 증기, 정전 같은 시야 제한 상황에서 구조 힌트가 도움이 되는지 확인
- 출력: 사람이 있을 가능성이 높은 구역, 통로 후보, 막힘 후보
- 평가지표: zone hit rate, blocked-path warning precision

---

## 13. 성공 기준

- 공실 반복 측정에서 구조 prior가 일정 수준 이상 재현된다.
- 단순 residual 대비 prior + residual이 false positive를 줄인다.
- 운영자가 경보 이유를 더 잘 이해한다.
- room type이나 opening candidate 같은 거친 구조 정보가 실제 의사결정에 도움이 된다.

---

## 14. 중단 기준

아래 신호가 보이면 이 연구축은 제품 핵심이 아니라 장기 연구로 내려야 한다.

- 방이 바뀔 때마다 성능이 급격히 무너진다.
- 구조 라벨 없이는 학습이 거의 수렴하지 않는다.
- 공실 반복 측정에서도 prior 재현성이 낮다.
- prior를 넣어도 anomaly detection 성능이 거의 개선되지 않는다.
- 출력이 그럴듯해 보여도 운영 설명력으로 이어지지 않는다.

---

## 15. 추천 시연 포지셔닝

이 연구축을 시연으로 쓸 때는 `침투`, `사전 정찰`, `SWAT 진입 지시` 같은 표현보다 아래가 안전하다.

- 저시야 구조 지원
- 연기 속 잔류자 탐색 보조
- 제한 구역 상태 무결성 확인
- 냉동창고 작업자 안전 보조
- 카메라 불가 환경의 공간 상태 해석

즉, `적을 찾는 기술`보다 `사람을 놓치지 않게 돕는 무카메라 공간 안전 레이어`가 더 적합하다.

---

## 16. 참고 연구 방향

- multipath-assisted localization and mapping
- channel-SLAM
- radio tomographic imaging
- CSI-based visual recovery and scene inference
- cross-scene domain adaptation in WiFi sensing

이 문서의 결론은 위 연구 흐름을 참고하되, 현재 본 서비스 프로젝트의 현실적 메시지는 `coarse structural prior`에 머물러야 한다는 점이다.

---

## 17. 최종 결론

구조 파악을 위한 추가 학습은 `가능성 있는 연구축`이다.  
하지만 현재 단계에서의 가장 합리적인 제품 정의는 여전히 `방의 변화를 탐지하고 해석하는 서비스`다.

따라서 권장 전략은 아래와 같다.

1. 제품 메인 축은 `baseline/residual 기반 변화 탐지`로 유지한다.
2. 구조 파악은 `RF Structural Prior`라는 상위 연구 축으로 별도 관리한다.
3. 시연에서는 정밀 지도 복원이 아니라 `거친 구조 힌트 + 현재 변화 해석`을 보여준다.
4. 구조 지원 시나리오는 `전술 침투`보다 `저시야 구조 및 안전` 쪽으로 포지셔닝한다.
