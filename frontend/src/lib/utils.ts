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
