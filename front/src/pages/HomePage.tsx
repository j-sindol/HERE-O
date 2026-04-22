import { useCounterStore } from '@/stores/useCounterStore'

export default function HomePage() {
  const { count, increment, reset } = useCounterStore()

  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-6 p-8">
      <h1 className="text-3xl font-semibold">S14P31A206</h1>
      <p className="text-gray-600">React + TS + Tailwind + Zustand + Router</p>

      <div className="flex items-center gap-3">
        <button
          onClick={increment}
          className="rounded-md bg-black px-4 py-2 text-white hover:bg-gray-800"
        >
          count: {count}
        </button>
        <button
          onClick={reset}
          className="rounded-md border px-4 py-2 hover:bg-gray-100"
        >
          reset
        </button>
      </div>
    </main>
  )
}
