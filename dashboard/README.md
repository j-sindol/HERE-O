# see-through Dashboard

`dashboard/`는 Vite + React 기반 소방관 대시보드 프로토타입입니다.

## Package Manager

이 디렉토리는 `pnpm` 기준으로 관리합니다.

```bash
pnpm install
pnpm dev
```

## Scripts

```bash
pnpm dev
pnpm lint
pnpm build
pnpm preview
```

## Routes

- `/` : 평시 대시보드
- `/disaster` : 재난 대시보드
- `/drill`, `/drill/:roomId` : 3D 상세 뷰

## Notes

- `docs/02-설계/mockup.html` 기준으로 화면 parity를 맞추고 있습니다.
- 재난 세션 스트림은 공통 레이아웃에서 한 번만 실행됩니다.
