type Props = {
  mode: '2d' | '3d'
  onToggle: () => void
}

export function RenderModeToggle({ mode, onToggle }: Props) {
  return (
    <button
      type="button"
      onClick={onToggle}
      className="absolute right-2 top-2 z-50 rounded border border-border-subtle bg-surface-panel/80 px-2 py-1 text-[11px] text-text-secondary backdrop-blur-sm transition hover:border-action-primary hover:text-action-primary"
    >
      {mode === '3d' ? '2D' : '3D'}
    </button>
  )
}
