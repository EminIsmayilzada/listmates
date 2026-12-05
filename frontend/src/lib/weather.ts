// The weather forecast for Baku (issue #20). Backend: app/routes/weather.py, from Open-Meteo.
import {
  CloudDrizzleIcon,
  CloudFogIcon,
  CloudIcon,
  CloudLightningIcon,
  CloudRainIcon,
  CloudSnowIcon,
  CloudSunIcon,
  SunIcon,
  type LucideIcon,
} from 'lucide-react'

import { api } from '@/lib/api'
import { today } from '@/lib/dates'

export type WeatherIconName = 'sun' | 'cloud-sun' | 'cloud' | 'fog' | 'drizzle' | 'rain' | 'snow' | 'storm'

export type WeatherDay = {
  date: string // "2026-12-05", a Baku day
  weatherCode: number // WMO code
  label: string // "Light rain"
  icon: WeatherIconName
  tempMax: number | null // °C
  tempMin: number | null
}

/** The forecast is 16 days long; the backend keeps it for 3 hours, and so does the browser. */
export const FORECAST_DAYS = 16
export const WEATHER_CACHE_MS = 3 * 60 * 60 * 1000
export const WEATHER_KEY = ['weather', FORECAST_DAYS] as const

/** One request for the whole forecast: the My lists widget and every task's icon share it. */
export function fetchForecast() {
  return api.get<WeatherDay[]>(`/weather?days=${FORECAST_DAYS}`)
}

/** The days from today on. The cached forecast may be from before midnight. */
export function upcomingDays(forecast: WeatherDay[] | undefined): WeatherDay[] {
  const now = today()
  return forecast?.filter((day) => day.date >= now) ?? []
}

export function dayForecast(forecast: WeatherDay[] | undefined, date: string): WeatherDay | undefined {
  return date >= today() ? forecast?.find((day) => day.date === date) : undefined
}

export const WEATHER_ICONS: Record<WeatherIconName, LucideIcon> = {
  sun: SunIcon,
  'cloud-sun': CloudSunIcon,
  cloud: CloudIcon,
  fog: CloudFogIcon,
  drizzle: CloudDrizzleIcon,
  rain: CloudRainIcon,
  snow: CloudSnowIcon,
  storm: CloudLightningIcon,
}

export const WEATHER_ICON_COLORS: Record<WeatherIconName, string> = {
  sun: 'text-amber-500',
  'cloud-sun': 'text-amber-500',
  cloud: 'text-slate-500',
  fog: 'text-slate-500',
  drizzle: 'text-sky-600',
  rain: 'text-sky-600',
  snow: 'text-sky-400',
  storm: 'text-violet-600',
}

/** 14.6 -> "15°"; no value -> "–". */
export function formatTemp(value: number | null): string {
  return value === null ? '–' : `${Math.round(value)}°`
}
