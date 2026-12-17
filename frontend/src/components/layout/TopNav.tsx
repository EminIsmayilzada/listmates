import { MenuIcon } from 'lucide-react'
import { Link, NavLink } from 'react-router-dom'

import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'

import { Logo } from './Logo'
import { NAV_ITEMS } from './nav-items'
import { NotificationsBell } from './NotificationsBell'
import { PeopleSearch } from './PeopleSearch'
import { UserMenu } from './UserMenu'

export function TopNav() {
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-card">
      <div className="mx-auto flex h-15 max-w-6xl items-center gap-2 px-4 sm:px-6">
        {/* Phone and tablet: the sections move into a menu */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open menu">
              <MenuIcon />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" className="w-48">
            {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
              <DropdownMenuItem key={to} asChild>
                <Link to={to}>
                  <Icon />
                  {label}
                </Link>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>

        <Link to="/lists" aria-label="ListMates, my lists">
          <Logo />
        </Link>

        {/* Desktop: the sections sit in the bar */}
        <nav className="ml-2 hidden self-stretch lg:flex xl:ml-4" aria-label="Main">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  // A 2px underline on the bar's bottom edge marks the page you are on.
                  '-mb-px flex items-center gap-1.5 border-b-2 px-2.5 text-sm whitespace-nowrap transition-colors xl:px-3',
                  isActive
                    ? 'border-teal-bright font-semibold text-teal-dark'
                    : 'border-transparent font-medium text-muted-foreground hover:border-line-strong hover:text-foreground',
                )
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-1">
          <PeopleSearch />
          <NotificationsBell />
          <UserMenu />
        </div>
      </div>
    </header>
  )
}
