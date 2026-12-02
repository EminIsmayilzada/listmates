import {
  ChartColumnIcon,
  Gamepad2Icon,
  ListChecksIcon,
  NotebookTextIcon,
  NewspaperIcon,
  UsersIcon,
  type LucideIcon,
} from 'lucide-react'

export type NavItem = {
  to: string
  label: string
  icon: LucideIcon
}

// The main sections in the top navigation, in order.
export const NAV_ITEMS: NavItem[] = [
  { to: '/lists', label: 'My lists', icon: NotebookTextIcon },
  { to: '/feed', label: 'Feed', icon: NewspaperIcon },
  { to: '/tasks', label: 'My tasks', icon: ListChecksIcon },
  { to: '/groups', label: 'Groups', icon: UsersIcon },
  { to: '/game', label: 'Game', icon: Gamepad2Icon },
  { to: '/report', label: 'Report', icon: ChartColumnIcon },
]
