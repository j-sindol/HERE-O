<div align="center">

# 🖥 HERE:O — Frontend

**화재·구조 관제 대시보드**

건물/세대/디바이스 관리와 실시간 감시 모드(재실 층 표시, 화점·구조요청 위치 표시)를 제공하는 웹 관제 화면.

<br/>

![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Vite](https://img.shields.io/badge/Vite-8-646CFF?style=flat-square&logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind-4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)
![Zustand](https://img.shields.io/badge/Zustand-5-433E38?style=flat-square)
![STOMP](https://img.shields.io/badge/STOMP%2FSockJS-realtime-FF6C37?style=flat-square)

</div>

> `front/` 폴더 전용 작업 규칙은 [CLAUDE.md](./CLAUDE.md)를 따릅니다 (루트 [../CLAUDE.md](../CLAUDE.md) 공통 규칙 + 본 폴더 규칙).

---

## 🧰 Tech Stack

| 구분 | 내용 |
|------|------|
| Language | TypeScript ~6.0 |
| Framework | React 19 (React Compiler 활성화) |
| Build | Vite 8 |
| Router | react-router-dom v7 (Data Router) |
| State | zustand v5 |
| Styling | Tailwind CSS v4 |
| HTTP | axios |
| Realtime | @stomp/stompjs + sockjs-client |
| Mock | MSW (Mock Service Worker) |
| Lint / Format | ESLint 9 (flat config) + Prettier 3 |

> 패키지 추가/제거는 반드시 **npm**을 사용합니다 (`package-lock.json` 기준).

---

## 📂 Directory Structure

```text
front/src/
├── app/          # 앱 레벨 설정 (router, provider)
├── pages/        # 라우트 단위 페이지 (*Page.tsx)
├── features/     # 도메인/기능 단위 모듈 (UI + 로직 응집)
├── components/   # 기능 무관 재사용 공통 컴포넌트
├── hooks/        # 전역/공통 커스텀 훅
├── stores/       # zustand 스토어
├── lib/          # 외부 라이브러리 래퍼, 유틸 (env 검증 등)
├── mocks/        # MSW 핸들러 / mock STOMP
├── types/        # 전역 타입
├── styles/       # 전역 스타일
├── index.css     # Tailwind entry
└── main.tsx      # 엔트리 포인트
```

- `@/` → `src/` path alias 사용 권장 (`../../` 지양)
- 배치 기준 · 네이밍 · 디자인 토큰 규칙은 [CLAUDE.md](./CLAUDE.md) 참고

---

## 🚀 Getting Started

```bash
npm install            # 의존성 설치
npm run dev            # 개발 서버 → http://localhost:5173
npm run build          # tsc -b && vite build → dist/
npm run preview        # 빌드 결과 미리보기
```

### Scripts

| 명령 | 설명 |
|------|------|
| `npm run dev` | Vite 개발 서버 |
| `npm run build` | 타입체크 + 프로덕션 빌드 |
| `npm run lint` | ESLint |
| `npm run format` | Prettier 적용 (write) |
| `npm run format:check` | Prettier 검사만 |

> PR 전 `npm run lint && npm run format:check && npm run build`가 모두 통과해야 합니다.

---

## ⚙️ Environment Variables

`VITE_` 프리픽스. 런타임 검증 위치: [src/lib/env.ts](./src/lib/env.ts) (세 변수 모두 필수, 빌드 타임 주입).

| 변수 | 용도 | 로컬 예시 | 프로덕션 |
|------|------|-----------|----------|
| `VITE_API_BASE_URL` | REST API (끝 슬래시 없음) | `http://localhost:8080/api/v1` | `https://k14a206.p.ssafy.io/api/v1` |
| `VITE_WS_URL` | STOMP(SockJS) 엔드포인트 | `http://localhost:8080/ws` | `https://k14a206.p.ssafy.io/ws` |
| `VITE_USE_MOCK` | MSW + mock STOMP 사용 여부 | `false` | `false` |

> - SockJS는 `http(s)://` 스킴을 사용합니다(`ws/wss` 불가) — 내부적으로 WebSocket 업그레이드를 처리합니다.
> - `VITE_USE_MOCK=true`면 백엔드 없이 MSW + mock STOMP로 화면 개발이 가능합니다.
> - 도메인/엔드포인트 변경 시 **프론트 이미지 재빌드**가 필요합니다.

---

## 🔗 Links

- [CLAUDE.md](./CLAUDE.md) — 프론트 작업 규칙 (스택/네이밍/디자인 토큰)
- [DESIGN.md](./DESIGN.md) — 디자인 토큰 Source of Truth
- [../docs/api/api-spec.md](../docs/api/api-spec.md) — REST / WebSocket(STOMP) 계약 (JSON **camelCase**)
- [../exec/build-and-deploy.md](../exec/build-and-deploy.md) — 빌드/배포 (§1.2)
