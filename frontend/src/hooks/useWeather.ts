import { useQuery } from '@tanstack/react-query'

import { fetchForecast, WEATHER_CACHE_MS, WEATHER_KEY } from '@/lib/weather'

/**
 * The 16-day forecast for Baku. Every component that calls this shares one request, kept for 3 hours
 * (like the backend's cache). A failure is retried once; the weather is never worth a long wait.
 * With enabled=false it never asks the server but still shows a forecast another component loaded.
 */
export function useWeather(enabled = true) {
  return useQuery({
    queryKey: WEATHER_KEY,
    queryFn: fetchForecast,
    enabled,
    staleTime: WEATHER_CACHE_MS,
    gcTime: WEATHER_CACHE_MS,
    retry: 1,
  })
}
