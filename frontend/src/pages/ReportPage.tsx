import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { format } from 'date-fns'
import { BarChart3Icon, LightbulbIcon, Loader2Icon, MailIcon, SparklesIcon } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { toast } from 'sonner'

import { StatCard } from '@/components/report/StatCard'
import { WeekdayChart } from '@/components/report/WeekdayChart'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { isApiError } from '@/lib/api'
import { errorMessage } from '@/lib/errors'
import {
  emailReport,
  fetchReport,
  generateReport,
  monthLabel,
  monthName,
  recentMonths,
  REPORTS_KEY,
  reportKey,
} from '@/lib/reports'
import type { MonthlyReport, ReportStats } from '@/lib/types'

/** The AI monthly report (issue #22): one month's numbers, put into words by the AI. */
export function ReportPage() {
  const queryClient = useQueryClient()
  const months = recentMonths(6)
  const [month, setMonth] = useState(months[0]) // last month: the one the 1st-of-the-month job makes

  const report = useQuery({ queryKey: reportKey(month), queryFn: () => fetchReport(month) })
  const notFound = isApiError(report.error, 'REPORT_NOT_FOUND')

  const generate = useMutation({
    mutationFn: generateReport,
    onSuccess: async (result) => {
      await queryClient.invalidateQueries({ queryKey: REPORTS_KEY }) // keep the spinner until it is shown
      toast.success(result.message)
    },
    onError: (error) => toast.error(errorMessage(error, "Couldn't make the report. Please try again.")),
  })

  const navigate = useNavigate()
  const sendEmail = useMutation({
    mutationFn: emailReport,
    onSuccess: (result) => toast.success(result.message),
    onError: (error) => {
      if (isApiError(error, 'EMAIL_OPTED_OUT')) {
        toast.error(error.message, { action: { label: 'Settings', onClick: () => navigate('/settings') } })
      } else {
        toast.error(errorMessage(error, "Couldn't send the email. Please try again."))
      }
    },
  })

  const generateButton = (
    <Button onClick={() => generate.mutate(month)} disabled={generate.isPending}>
      {generate.isPending ? <Loader2Icon className="animate-spin" /> : <SparklesIcon />}
      {generate.isPending ? 'Generating…' : 'Generate now'}
    </Button>
  )

  return (
    <section className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Monthly report</h1>
          <p className="text-sm text-muted-foreground">Your month in numbers, with an AI summary and tips.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Select value={month} onValueChange={setMonth} disabled={generate.isPending}>
            <SelectTrigger className="w-44" aria-label="Month">
              <SelectValue>{monthLabel(month)}</SelectValue>
            </SelectTrigger>
            <SelectContent>
              {months.map((choice) => (
                <SelectItem key={choice} value={choice}>
                  {monthLabel(choice)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {report.data && (
            <Button
              variant="outline"
              onClick={() => sendEmail.mutate(month)}
              disabled={sendEmail.isPending || generate.isPending}
            >
              {sendEmail.isPending ? <Loader2Icon className="animate-spin" /> : <MailIcon />}
              {sendEmail.isPending ? 'Sending…' : 'Send to my email'}
            </Button>
          )}
          {!notFound && generateButton}
        </div>
      </div>

      {report.isPending && <ReportSkeleton />}

      {notFound && (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border bg-card px-6 py-12 text-center">
          <BarChart3Icon className="size-8 text-teal" />
          <p className="font-semibold">No report for {monthLabel(month)} yet</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            Reports are made on the 1st of each month. You can make this one now from your activity.
          </p>
          {generateButton}
        </div>
      )}

      {report.isError && !notFound && (
        <div className="rounded-xl border border-border bg-card p-6 text-center">
          <p className="mb-3 text-muted-foreground">Couldn't load the report: {report.error.message}</p>
          <Button variant="outline" onClick={() => report.refetch()}>
            Try again
          </Button>
        </div>
      )}

      {report.data && <Report report={report.data} />}
    </section>
  )
}

function Report({ report }: { report: MonthlyReport }) {
  const { stats, ai } = report
  const previous = stats.previous
  const before = monthName(previous.month)

  return (
    <div className="space-y-6">
      {/* The big opening line, "Wrapped" style. */}
      <header className="rounded-2xl bg-ink px-6 py-8 text-white sm:px-10 sm:py-12">
        <p className="text-sm font-medium tracking-wide text-teal-soft uppercase">{monthLabel(report.month)}</p>
        <h2 className="mt-2 text-3xl leading-tight font-bold tracking-tight break-words sm:text-5xl">
          {ai ? ai.headline : `Your ${monthName(report.month)} in numbers`}
        </h2>
      </header>

      {!ai && (
        <p className="flex items-start gap-2 rounded-xl border border-border bg-card p-4 text-sm text-muted-foreground">
          <SparklesIcon className="mt-0.5 size-4 shrink-0 text-teal" />
          The AI summary isn't available right now. Try Generate now again later.
        </p>
      )}

      <ul className="grid grid-cols-2 gap-3 lg:grid-cols-3" aria-label="Your numbers">
        <StatCard
          label="Tasks completed"
          value={stats.tasksCompleted}
          previous={previous.tasksCompleted}
          previousMonth={before}
          hint={`${stats.tasksMissed} missed`}
        />
        <StatCard
          label="Completion rate"
          value={stats.completionRate}
          previous={previous.completionRate}
          previousMonth={before}
          unit="%"
          changeUnit="pts"
          hint="Completed out of completed + missed"
        />
        <StatCard
          label="Best streak"
          value={stats.bestStreak}
          previous={previous.bestStreak}
          previousMonth={before}
          hint={days(stats.bestStreak, 'in a row with a completed task')}
        />
        <StatCard
          label="Active days"
          value={stats.activeDays}
          previous={previous.activeDays}
          previousMonth={before}
          hint="Days you completed a task"
        />
        <StatCard
          label="Games played"
          value={stats.gameDaysPlayed}
          previous={previous.gameDaysPlayed}
          previousMonth={before}
          hint={`Days you played · ${stats.gamesSolved} solved`}
        />
        <StatCard
          label="Nudges that worked"
          value={stats.nudgedCompletedWithin24h}
          previous={previous.nudgedCompletedWithin24h}
          previousMonth={before}
          hint={`Of ${stats.nudgesReceived} received: done within 24 hours`}
        />
      </ul>

      <section className="space-y-3 rounded-xl border border-border bg-card p-4 sm:p-6">
        <h3 className="font-semibold">Tasks completed by day of the week</h3>
        {stats.tasksCompleted > 0 ? (
          <WeekdayChart counts={stats.completedByWeekday} />
        ) : (
          <p className="text-sm text-muted-foreground">You didn't complete any tasks this month.</p>
        )}
        <p className="text-sm">{bestTimeSentence(stats)}</p>
      </section>

      {ai && (
        <>
          <section className="space-y-3">
            <h3 className="text-lg font-semibold">What stood out</h3>
            <ol className="grid gap-3 sm:grid-cols-3">
              {ai.observations.map((sentence, index) => (
                <li key={index} className="rounded-xl border border-border bg-card p-4">
                  <span className="mb-2 flex size-7 items-center justify-center rounded-full bg-teal-soft text-sm font-semibold text-teal-dark">
                    {index + 1}
                  </span>
                  <p className="text-sm">{sentence}</p>
                </li>
              ))}
            </ol>
          </section>

          <section className="rounded-xl bg-teal px-5 py-6 text-white sm:px-8">
            <h3 className="text-sm font-medium tracking-wide text-teal-soft uppercase">Compared with {before}</h3>
            <p className="mt-2 text-lg font-medium sm:text-xl">{ai.comparison}</p>
          </section>

          <section className="space-y-3">
            <h3 className="text-lg font-semibold">Tips for next month</h3>
            <ul className="space-y-2">
              {ai.tips.map((tip, index) => (
                <li key={index} className="flex items-start gap-3 rounded-xl border border-border bg-card p-4 text-sm">
                  <LightbulbIcon className="mt-0.5 size-4 shrink-0 text-teal" />
                  {tip}
                </li>
              ))}
            </ul>
          </section>
        </>
      )}

      <p className="text-xs text-muted-foreground">
        Made {format(new Date(report.updatedAt), 'MMM d, yyyy, HH:mm')}. The numbers come from your activity; the AI
        only puts them into words.
      </p>
    </div>
  )
}

function days(count: number, rest: string) {
  return `${count === 1 ? 'Day' : 'Days'} ${rest}`
}

/** 18 -> "18:00 and 19:00"; 23 -> "23:00 and 00:00". */
function hourRange(hour: number) {
  const pad = (value: number) => String(value % 24).padStart(2, '0')
  return `${pad(hour)}:00 and ${pad(hour + 1)}:00`
}

/** "You got the most done on Mondays, most often between 18:00 and 19:00." */
function bestTimeSentence(stats: ReportStats) {
  if (stats.bestWeekday === null || stats.bestHour === null) {
    return 'Complete a few tasks and your best day and hour will show up here.'
  }
  return `You got the most done on ${stats.bestWeekday}s, most often between ${hourRange(stats.bestHour)} (Baku time).`
}

function ReportSkeleton() {
  return (
    <div className="space-y-6" aria-label="Loading the report">
      <Skeleton className="h-40 w-full rounded-2xl" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        {[0, 1, 2, 3, 4, 5].map((n) => (
          <Skeleton key={n} className="h-28 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-64 w-full rounded-xl" />
    </div>
  )
}
