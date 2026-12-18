import { LogOutIcon, SettingsIcon, UserIcon, UserPlusIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { useAuth, useLogout } from '@/hooks/useAuth'
import { useFollowRequests } from '@/hooks/useFollow'
import { initials } from '@/lib/utils'

export function UserMenu() {
  const { user } = useAuth()
  const logout = useLogout()
  const requests = useFollowRequests()
  const waiting = requests.data?.length ?? 0
  if (!user) return null

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative rounded-full"
          aria-label={waiting > 0 ? `Account menu, ${waiting} follow ${waiting === 1 ? 'request' : 'requests'}` : 'Account menu'}
        >
          <Avatar className="size-8">
            {user.avatarUrl && <AvatarImage src={user.avatarUrl} alt="" referrerPolicy="no-referrer" />}
            <AvatarFallback className="bg-coral-soft font-semibold text-coral-dark">{initials(user.name)}</AvatarFallback>
          </Avatar>
          {waiting > 0 && (
            <span className="absolute top-0.5 right-0.5 size-2.5 rounded-full bg-coral ring-2 ring-card" aria-hidden />
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-56">
        <DropdownMenuLabel className="flex flex-col">
          <span className="truncate font-semibold text-foreground">{user.name}</span>
          <span className="truncate text-xs font-normal text-muted-foreground">{user.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to={`/u/${user.id}`}>
            <UserIcon />
            Profile
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to="/follow-requests">
            <UserPlusIcon />
            Follow requests
            {waiting > 0 && (
              <span className="ml-auto rounded-[4px] bg-coral px-1.5 text-xs font-bold text-white">{waiting}</span>
            )}
          </Link>
        </DropdownMenuItem>
        <DropdownMenuItem asChild>
          <Link to="/settings">
            <SettingsIcon />
            Settings
          </Link>
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem disabled={logout.isPending} onSelect={() => logout.mutate()}>
          <LogOutIcon />
          Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
