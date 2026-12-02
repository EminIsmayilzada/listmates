import { Button } from '@/components/ui/button'

// Temporary start page. The real layout, routes and pages come in the
// next commit ("Add app layout, routes and API client").
function App() {
  return (
    <main className="flex min-h-svh flex-col items-center justify-center gap-4 p-6">
      <h1 className="text-3xl font-semibold">ListMates</h1>
      <p className="text-muted-foreground">Socializing through productivity.</p>
      <Button>Get started</Button>
    </main>
  )
}

export default App
