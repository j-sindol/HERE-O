import { Link } from 'react-router-dom'

export default function NotFoundPage() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 p-8">
      <h1 className="text-2xl font-semibold">404</h1>
      <p className="text-gray-600">페이지를 찾을 수 없습니다.</p>
      <Link to="/" className="text-blue-600 underline">
        홈으로
      </Link>
    </main>
  )
}
