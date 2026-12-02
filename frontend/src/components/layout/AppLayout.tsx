import { Outlet } from 'react-router-dom'

import { Toaster } from '@/components/ui/sonner'

import { TopNav } from './TopNav'

export function AppLayout() {
  return (
    <div className="min-h-svh">
      <TopNav />
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        <Outlet />
      </main>
      <Toaster theme="light" position="bottom-right" />
    </div>
  )
}
