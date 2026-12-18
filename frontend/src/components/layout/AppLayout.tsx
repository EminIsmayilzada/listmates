import { Outlet } from 'react-router-dom'

import { LegalLinks } from '@/components/legal/LegalLinks'
import { Toaster } from '@/components/ui/sonner'

import { CalendarResultToast } from './CalendarResultToast'
import { GoogleReconnectBanner } from './GoogleReconnectBanner'
import { TopNav } from './TopNav'

export function AppLayout() {
  return (
    // overflow-x-clip: PageHeader is as wide as the window (100vw), which with a classic scrollbar
    // is a few pixels wider than the page. Clip, not hidden, so the sticky navbar still works.
    <div className="flex min-h-svh flex-col overflow-x-clip">
      <GoogleReconnectBanner />
      <TopNav />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        <Outlet />
      </main>
      <footer className="border-t border-border py-4">
        <LegalLinks />
      </footer>
      <Toaster theme="light" position="bottom-right" />
      <CalendarResultToast />
    </div>
  )
}
