import { GlobeIcon } from 'lucide-react'
import type { SVGProps } from 'react'

import { Button } from '@/components/ui/button'
import type { SocialLinks } from '@/lib/types'
import { SOCIAL_LINKS } from '@/lib/users'

// lucide no longer has brand icons, so these are drawn in the same style (24x24, 2px strokes).
function InstagramIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" {...props}>
      <rect x="2" y="2" width="20" height="20" rx="5" />
      <circle cx="12" cy="12" r="4" />
      <path d="M17.5 6.5h.01" />
    </svg>
  )
}

function TikTokIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" {...props}>
      <path d="M14 3v11.5a4.5 4.5 0 1 1-4.5-4.5" />
      <path d="M14 3c0 2.8 2.2 5 5 5" />
    </svg>
  )
}

function FacebookIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" {...props}>
      <path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z" />
    </svg>
  )
}

const ICONS = { instagram: InstagramIcon, tiktok: TikTokIcon, facebook: FacebookIcon, website: GlobeIcon }

/** Icon buttons for the links a user set, opening in a new tab. Nothing when there are none. */
export function SocialLinksRow({ links, name }: { links: SocialLinks; name: string }) {
  const set = SOCIAL_LINKS.filter(({ key }) => links[key])
  if (set.length === 0) return null
  return (
    <ul className="flex items-center gap-1" aria-label={`${name}'s links`}>
      {set.map(({ key, label }) => {
        const Icon = ICONS[key]
        return (
          <li key={key}>
            <Button variant="ghost" size="icon-sm" className="text-muted-foreground hover:text-teal" asChild>
              <a href={links[key]} target="_blank" rel="noopener noreferrer nofollow" aria-label={label} title={label}>
                <Icon />
              </a>
            </Button>
          </li>
        )
      })}
    </ul>
  )
}
