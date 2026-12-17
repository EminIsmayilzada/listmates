# ListMates redesign: "Teal & Coral" (plan)

Goal: the site should not look bland. Use brighter colors and sharper shapes, and keep the
minimal layout we have now. It should stay a social to-do app, not look like a dashboard.
This plan covers styling only. No backend changes, and no changes to routes or data.

## Decisions (chosen by Ali)

| Topic         | Choice |
|---------------|--------|
| Palette       | Teal `#14C2B5` + coral `#FF7A4D` (Ali first picked `#4BA39F` + `#EA9574` after two mockups, then asked for more saturated versions; petrol `#214752` was too dark) |
| Color use     | Accents plus a few solid color blocks |
| Shapes        | Small radius (4–6px), hairline borders, no soft shadows |
| Font          | Space Grotesk |
| Page          | Pure white |
| Color blocks  | Page header band, a colored strip on top of each list card, the Today panel and empty states, and a split sign-in page |
| Navbar        | White bar; the active tab has teal text and a teal underline |
| Motion        | Playful: small click feedback, cards sliding in, confetti when a list is finished |

## Design tokens

| Token            | Value     | Used for |
|------------------|-----------|----------|
| `teal`           | `#0E9E93` | Fills that carry white text: primary buttons, header band, checked boxes, avatars |
| `teal-hover`     | `#0B877E` | Button hover |
| `teal-bright`    | `#14C2B5` | The brand teal, only where there is no text: Personal strip, active tab underline, focus ring |
| `teal-strong`    | `#0B6E66` | Teal text and links on white (5.8:1), active tab text |
| `teal-light`     | `#7FE3DA` | Network strip |
| `teal-soft`      | `#E3F7F5` | Today panel, empty states, secondary buttons, Network badge, Due badge |
| `coral`          | `#F0541F` | Fills that carry white text: New list button on the band, unread and request badges, header tag |
| `coral-hover`    | `#DC4614` | Coral button hover |
| `coral-bright`   | `#FF7A4D` | The brand coral, only where there is no text: Group strip, logo dot |
| `coral-strong`   | `#B43A0E` | Coral text on `coral-soft` (5.0:1) |
| `coral-light`    | `#FFB89E` | Public strip, Group badge (with `#7A2E10` text, 5.5:1) |
| `coral-soft`     | `#FFF0EA` | Public badge, Daily badge, your own reaction chip, notification highlight |
| `ink`            | `#0B1220` | Main text |
| `ink-muted`      | `#5B6472` | Secondary text (6:1 on white) |
| `line`           | `#E5E7EB` | Hairline borders and dividers |
| `line-strong`    | `#D1D5DB` | Input borders, card border on hover |
| `page` / `card`  | `#FFFFFF` | Page and card background |
| `danger`         | `#DC2626` on `#FEF2F2` | Overdue, missed, delete |

**Contrast rule:** text on teal and on coral fills is white. Ali chose light text after step 2,
then asked for more saturated colors after step 3, so the fills are brighter than a strict
4.5:1 allows: white is 3.3:1 on `teal` `#0E9E93` and 3.5:1 on `coral` `#F0541F`. That passes
for large text (the band title) and is acceptable for bold labels; keep any text on these
fills large, semibold or bold, never small and regular. The brightest `#14C2B5` and
`#FF7A4D` are kept for strips and decoration with no text on them. Teal text on white uses
`teal-strong` (6.1:1).

List card strip colors (4px top edge, matching the visibility badge):
Personal `#14C2B5` · Network `#7FE3DA` · Public `#FFB89E` · Group `#FF7A4D`.

Shape: cards and dialogs 6px; buttons, inputs, chips and checkboxes 4px. Borders are 1px `line`.
No blurred shadows, except one small shadow on floating layers (popovers, menus, toasts) so they
stand out from the page.

Type (Space Grotesk, from `@fontsource-variable/space-grotesk`, which replaces Bricolage):
page title 30px / 700 / -0.02em · section title 16px / 600 · body 15px / 400 ·
counters and dates use `tabular-nums`.

## Steps (one commit each, on `feature/vivid-design`)

1. **Tokens, font, shared components.** Update `index.css` (the `@theme` block and the shadcn
   variables) and the shadcn files in `components/ui/` (button, badge, card, checkbox, input,
   select, dialog, popover, dropdown-menu, tabs, switch, sonner).
   *Commit: "Add teal and coral design tokens"*
2. **Navbar and header band.** Restyle `TopNav` and `UserMenu`, make the unread badge in
   `NotificationsBell` coral, and add a shared `PageHeader` with a teal band. Use it on
   My lists, My tasks, Groups and Feed; other pages keep a plain title.
   *Commit: "Restyle navbar and add page header band"*
3. **Lists.** `ListCard` and `PublicListCard` get the strip; also `ListPage`, `TaskRow`,
   `TaskBadges`, `VisibilityBadge`, `ReactionBar` (coral active chip) and `CommentsSection`.
   *Commit: "Restyle list cards and list page"*
4. **Other pages.** A Today panel on My tasks and the empty states; also Groups and Group,
   Feed, Profile, People, Game (word grid and sudoku colors), Report (chart in teal and
   coral), Settings, Search and Follow requests.
   *Commit: "Restyle tasks, groups, feed and other pages"*
5. **Sign-in page.** Split layout: a teal block on the left with a large white "ListMates" title and
   the tagline, plus a coral accent; the Google sign-in on the right. On a phone the
   two halves stack.
   *Commit: "Add split layout to sign-in page"*
6. **Motion.**
   - Checkbox pop, 160ms.
   - Buttons move 1px down when pressed.
   - Reaction count bumps when it changes.
   - List cards fade and slide in on first load (staggered 30ms).
   - A short teal and coral confetti burst when the last open task of a list is checked.
     Small in-house component, no new dependency.
   - Everything turns off under `prefers-reduced-motion`.
   *Commit: "Add micro-interactions and list-complete confetti"*

## Checks after each step
`npm run build` and `npm run lint` in `frontend/` (the 3 old shadcn warnings are expected).
Then check in the browser pane at http://localhost:5173 as a seed user, on desktop and at
375px width, and take a screenshot of each page changed. The handoff's token and cleanup
rules apply.

## Not included
Dark mode (the `.dark` variables are not used anywhere), backend, new features, and
`docs/assignment2/`.
