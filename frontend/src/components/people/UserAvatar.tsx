import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { cn, initials } from '@/lib/utils'

type Props = {
  name: string
  avatarUrl: string | null
  className?: string
  fallbackClassName?: string
}

/** A person's picture, or their initials on teal when they have none. */
export function UserAvatar({ name, avatarUrl, className, fallbackClassName }: Props) {
  return (
    <Avatar className={cn('size-9', className)}>
      {/* Google pictures load only without a referrer */}
      {avatarUrl && <AvatarImage src={avatarUrl} alt="" referrerPolicy="no-referrer" />}
      <AvatarFallback className={cn('bg-teal font-semibold text-white', fallbackClassName)}>{initials(name)}</AvatarFallback>
    </Avatar>
  )
}
