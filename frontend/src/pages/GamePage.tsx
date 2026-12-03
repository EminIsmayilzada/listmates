import { DailySudoku } from '@/components/game/DailySudoku'
import { DailyWord } from '@/components/game/DailyWord'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

/** The daily games (issues #17-#19, #21): the Daily Word and the daily Sudoku. */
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
          <DailySudoku />
        </TabsContent>
      </Tabs>
    </section>
  )
}
