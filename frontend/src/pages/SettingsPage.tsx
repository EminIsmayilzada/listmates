import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { toast } from 'sonner'

import { CalendarSettings } from '@/components/calendar/CalendarSettings'
import { PageHeader } from '@/components/layout/PageHeader'
import { FieldError } from '@/components/lists/FieldError'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Switch } from '@/components/ui/switch'
import { Textarea } from '@/components/ui/textarea'
import { AUTH_QUERY_KEY, useAuth } from '@/hooks/useAuth'
import { errorMessage, fieldError } from '@/lib/errors'
import type { CurrentUser, SocialLinks } from '@/lib/types'
import { MAX_BIO_LENGTH, SOCIAL_LINKS, updateProfile, userKey } from '@/lib/users'

/** /settings: bio, social links and whether ListMates may email you (PATCH /me), and Google Calendar. */
export function SettingsPage() {
  const { user } = useAuth()
  if (!user) return null
  return (
    <section className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        title="Settings"
        description="Your profile, emails and Google Calendar."
        width="max-w-2xl"
        action={
          <Button variant="outline" asChild>
            <Link to={`/u/${user.id}`}>View my profile</Link>
          </Button>
        }
      />
      <SettingsForm key={user.id} user={user} />
      <CalendarSettings user={user} />
    </section>
  )
}

function SettingsForm({ user }: { user: CurrentUser }) {
  const queryClient = useQueryClient()
  const [bio, setBio] = useState(user.bio)
  const [links, setLinks] = useState<SocialLinks>(user.socialLinks)
  const [emailsOn, setEmailsOn] = useState(!user.emailOptOut)

  const save = useMutation({
    mutationFn: () =>
      updateProfile({
        bio: bio.trim(),
        // Empty fields are left out, which removes those links.
        socialLinks: Object.fromEntries(
          Object.entries(links)
            .map(([key, value]) => [key, value?.trim() ?? ''])
            .filter(([, value]) => value),
        ),
        emailOptOut: !emailsOn,
      }),
    onSuccess: (saved) => {
      queryClient.setQueryData(AUTH_QUERY_KEY, saved)
      void queryClient.invalidateQueries({ queryKey: userKey(saved.id) })
      setBio(saved.bio)
      setLinks(saved.socialLinks)
      toast.success('Profile saved')
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    save.mutate()
  }

  const bioError = fieldError(save.error, 'bio')
  const linkErrors = SOCIAL_LINKS.map(({ key }) => fieldError(save.error, `socialLinks.${key}`))
  // An error that no field shows (e.g. the network) goes under the Save button.
  const shownInFields = bioError || linkErrors.some(Boolean)
  const generalError = save.isError && !shownInFields ? errorMessage(save.error) : undefined

  return (
    <form onSubmit={handleSubmit} className="space-y-6" noValidate>
      <Card>
        <CardContent className="space-y-5">
          <h2 className="text-base font-semibold">Profile</h2>
          <div className="space-y-2">
            <div className="flex items-baseline justify-between">
              <Label htmlFor="bio">Bio</Label>
              <span className="text-xs text-muted-foreground" aria-live="polite">
                {bio.length}/{MAX_BIO_LENGTH}
              </span>
            </div>
            <Textarea
              id="bio"
              value={bio}
              maxLength={MAX_BIO_LENGTH}
              rows={3}
              placeholder="A line about you: what you study, read or train for."
              onChange={(event) => setBio(event.target.value)}
              aria-invalid={!!bioError}
              aria-describedby={bioError ? 'bio-error' : undefined}
            />
            <FieldError id="bio-error" message={bioError} />
          </div>

          <fieldset className="space-y-3">
            <legend className="mb-1 text-sm font-medium">Links</legend>
            <p className="text-sm text-muted-foreground">Shown as icons on your profile. Leave a field empty to remove it.</p>
            {SOCIAL_LINKS.map(({ key, label, placeholder }, index) => (
              <div key={key} className="grid gap-1.5 sm:grid-cols-[7rem_1fr] sm:items-center sm:gap-3">
                <Label htmlFor={`link-${key}`}>{label}</Label>
                <div className="space-y-1">
                  <Input
                    id={`link-${key}`}
                    type="url"
                    inputMode="url"
                    value={links[key] ?? ''}
                    placeholder={placeholder}
                    maxLength={300}
                    onChange={(event) => setLinks((current) => ({ ...current, [key]: event.target.value }))}
                    aria-invalid={!!linkErrors[index]}
                    aria-describedby={linkErrors[index] ? `link-${key}-error` : undefined}
                  />
                  <FieldError id={`link-${key}-error`} message={linkErrors[index]} />
                </div>
              </div>
            ))}
          </fieldset>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="space-y-3">
          <h2 className="text-base font-semibold">Email</h2>
          <div className="flex items-start justify-between gap-4">
            <div className="space-y-1">
              <Label htmlFor="emails">Email me from ListMates</Label>
              <p className="text-sm text-muted-foreground">
                Your monthly report and nudges from friends, sent to {user.email}.
              </p>
            </div>
            <Switch id="emails" checked={emailsOn} onCheckedChange={setEmailsOn} />
          </div>
        </CardContent>
      </Card>

      <div className="flex items-center justify-end gap-3">
        {generalError && (
          <p role="alert" className="text-sm text-destructive">
            {generalError}
          </p>
        )}
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : 'Save'}
        </Button>
      </div>
    </form>
  )
}
