export { cn } from "cn"

/** "Aysel Mammadova" -> "AM": shown in an avatar when there is no picture. */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('')
}

/** The entrance delay of the nth card on a page (frontend/DESIGN.md step 6): 30ms apart, at most 300ms. */
export function riseDelay(index: number) {
  return `${Math.min(index, 10) * 30}ms`
}
