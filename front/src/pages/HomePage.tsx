import { Link } from 'react-router-dom'

export default function HomePage() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 p-8">
      <h1 className="text-3xl font-semibold">HERE:O</h1>
      <p className="text-text-secondary">관리자 메인 페이지는 준비 중입니다.</p>
      <Link to="/demo" className="text-action-secondary underline">
        Figma 데모 화면 보기
      </Link>
    </main>
  )
}
