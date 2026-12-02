import type { ReactNode } from 'react'

export function FullPageMessage({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-svh place-items-center p-6 text-center text-muted-foreground">
      <p>{children}</p>
    </div>
  )
}
