import { PuzzleIcon } from 'lucide-react'

import { DailyWord } from '@/components/game/DailyWord'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

/** The daily games (issues #17-#19): the Daily Word now, Sudoku later. */
export function GamePage() {
  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Game</h1>
        <p className="text-sm text-muted-foreground">A new puzzle every day. Play to keep your streak going.</p>
      </div>

      <Tabs defaultValue="word" className="gap-5">
        <TabsList className="w-full sm:w-fit">
          <TabsTrigger value="word" className="px-4">
            Daily Word
          </TabsTrigger>
          <TabsTrigger value="sudoku" className="px-4">
            Sudoku
          </TabsTrigger>
        </TabsList>

        <TabsContent value="word">
          <DailyWord />
        </TabsContent>

        <TabsContent value="sudoku">
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
            <PuzzleIcon className="size-8 text-teal" aria-hidden="true" />
            <p className="font-semibold">Coming soon</p>
            <p className="max-w-sm text-sm text-muted-foreground">
              A daily Sudoku is on its way. Until then, keep your streak going with the Daily Word.
            </p>
          </div>
        </TabsContent>
      </Tabs>
    </section>
  )
}
