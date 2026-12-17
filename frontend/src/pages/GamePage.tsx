import { DailySudoku } from '@/components/game/DailySudoku'
import { DailyWord } from '@/components/game/DailyWord'
import { PageHeader } from '@/components/layout/PageHeader'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

/** The daily games (issues #17-#19, #21): the Daily Word and the daily Sudoku. */
export function GamePage() {
  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <PageHeader title="Game" description="A new puzzle every day. Play to keep your streak going." width="max-w-2xl" />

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
