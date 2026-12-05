import { CloudOffIcon } from 'lucide-react'

import { Skeleton } from '@/components/ui/skeleton'
import { useWeather } from '@/hooks/useWeather'
import { addDays, toDate, today } from '@/lib/dates'
import { formatTemp, upcomingDays, WEATHER_ICON_COLORS, WEATHER_ICONS, type WeatherDay } from '@/lib/weather'
import { cn } from '@/lib/utils'

const SHOWN_DAYS = 4 // today and the next 3 days
const WEEKDAY = new Intl.DateTimeFormat('en-US', { weekday: 'short' })

function dayName(date: string): string {
  if (date === today()) return 'Today'
  if (date === addDays(today(), 1)) return 'Tomorrow'
  return WEEKDAY.format(toDate(date))
}

/** Today and the next 3 days in Baku, on My lists. */
export function WeatherWidget() {
  const weather = useWeather()
  const days = upcomingDays(weather.data).slice(0, SHOWN_DAYS)

  return (
    <section aria-label="Weather in Baku" className="rounded-xl border border-border bg-card p-3 sm:p-4">
      <h2 className="mb-2 text-sm font-semibold text-muted-foreground">Weather in Baku</h2>

      {weather.isPending && (
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4" aria-label="Loading the weather">
          {Array.from({ length: SHOWN_DAYS }, (_, n) => (
            <li key={n}>
              <Skeleton className="h-[72px] w-full" />
            </li>
          ))}
        </ul>
      )}

      {(weather.isError || (weather.isSuccess && days.length === 0)) && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <CloudOffIcon className="size-4" />
          The forecast isn't available right now.
        </p>
      )}

      {days.length > 0 && (
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {days.map((day) => (
            <WeatherDayTile key={day.date} day={day} />
          ))}
        </ul>
      )}
    </section>
  )
}

function WeatherDayTile({ day }: { day: WeatherDay }) {
  const Icon = WEATHER_ICONS[day.icon]
  return (
    <li
      className={cn(
        'flex items-center gap-3 rounded-lg px-3 py-2',
        day.date === today() ? 'bg-teal-soft' : 'bg-muted/60',
      )}
    >
      <Icon className={cn('size-7 shrink-0', WEATHER_ICON_COLORS[day.icon])} aria-hidden />
      <div className="min-w-0">
        <p className="text-sm font-semibold">{dayName(day.date)}</p>
        <p className="truncate text-xs text-muted-foreground" title={day.label}>
          {day.label}
        </p>
        <p className="text-sm tabular-nums">
          <span className="font-semibold">{formatTemp(day.tempMax)}</span>
          <span className="text-muted-foreground"> / {formatTemp(day.tempMin)}</span>
        </p>
      </div>
    </li>
  )
}
