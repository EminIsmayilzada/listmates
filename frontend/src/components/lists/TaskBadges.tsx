import { AlertCircleIcon, CalendarIcon, RepeatIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { useWeather } from '@/hooks/useWeather'
import { addDays, describeDay, today } from '@/lib/dates'
import type { Item } from '@/lib/types'
import { cn } from '@/lib/utils'
import { dayForecast, FORECAST_DAYS, formatTemp, WEATHER_ICON_COLORS, WEATHER_ICONS } from '@/lib/weather'

/** Small labels under a task: its due date (with the weather that day), "Daily", and "Missed yesterday". */
export function TaskBadges({ item }: { item: Item }) {
  const now = today()
  const overdue = item.dueDate !== null && item.dueDate < now && !item.done
  const missedYesterday = item.missedOn.includes(addDays(now, -1))
  // Only a due date within the forecast asks for it; all tasks share the one cached request.
  const inForecast = item.dueDate !== null && item.dueDate >= now && item.dueDate < addDays(now, FORECAST_DAYS)
  const weather = useWeather(inForecast)
  const forecast = item.dueDate ? dayForecast(weather.data, item.dueDate) : undefined
  const WeatherIcon = forecast ? WEATHER_ICONS[forecast.icon] : null

  if (!item.dueDate && !item.repeatDaily && !missedYesterday) return null

  return (
    <div className="flex flex-wrap gap-1.5 px-1 pb-1">
      {item.dueDate && (
        <Badge
          className={cn(
            overdue ? 'bg-destructive/10 text-destructive' : 'bg-teal-soft text-teal-dark',
            item.done && 'opacity-60',
          )}
        >
          <CalendarIcon />
          {overdue ? 'Overdue' : 'Due'} {describeDay(item.dueDate)}
        </Badge>
      )}
      {forecast && WeatherIcon && (
        <span
          className={cn('inline-flex items-center gap-1 text-xs tabular-nums', item.done && 'opacity-60')}
          title={`${forecast.label}, ${formatTemp(forecast.tempMax)} / ${formatTemp(forecast.tempMin)} in Baku`}
        >
          <WeatherIcon className={cn('size-3.5', WEATHER_ICON_COLORS[forecast.icon])} aria-hidden />
          <span className="sr-only">{forecast.label}, high</span>
          {formatTemp(forecast.tempMax)}
        </span>
      )}
      {item.repeatDaily && (
        <Badge className="bg-coral-soft text-coral-dark">
          <RepeatIcon />
          Daily
        </Badge>
      )}
      {missedYesterday && (
        <Badge className="bg-destructive text-white">
          <AlertCircleIcon />
          Missed yesterday
        </Badge>
      )}
    </div>
  )
}
