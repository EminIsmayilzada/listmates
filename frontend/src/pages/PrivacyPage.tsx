import { Link } from 'react-router-dom'

import { BulletList, ContactLink, ExternalLink, LegalPage, LegalSection } from '@/components/legal/LegalPage'

const USER_DATA_POLICY = 'https://developers.google.com/terms/api-services-user-data-policy'

/** Public: linked from the login page and from the Google sign-in consent screen. */
export function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy">
      <p>
        ListMates is a student project. It was built by Group 7 (Emin Ismayilzade, Suleyman Abiyev and Ali
        Garashli) for the course CSCI 3509 Intro to Software Engineering at ADA University, Baku. It is not a
        commercial service. This page explains what ListMates stores about you, why, and who else gets to see
        it. Questions go to <ContactLink />.
      </p>

      <LegalSection title="What we store">
        <BulletList>
          <li>
            <strong>From Google sign-in:</strong> your name, email address and profile picture. Nothing else.
          </li>
          <li>
            <strong>If you connect Google Calendar:</strong> a Google refresh token, so we can update your
            calendar (see below). The token is never shown to anyone, not even to you, and we delete it when you
            disconnect Calendar.
          </li>
          <li>
            <strong>What you create:</strong> your lists, tasks, notes and the images and PDFs you upload, your bio
            and profile links, and your settings.
          </li>
          <li>
            <strong>What you do with other people:</strong> who you follow and who follows you, follow requests,
            comments, reactions, nudges, notifications, groups and the tasks assigned to you.
          </li>
          <li>
            <strong>Games:</strong> your daily game results and streaks.
          </li>
          <li>
            <strong>Activity events:</strong> when you create, complete or miss a task, get a nudge or play a game.
            We use them only to build your monthly report.
          </li>
          <li>
            <strong>Technical logs:</strong> our server logs each request (time, address requested, result and
            your IP address) so we can find and fix errors.
          </li>
        </BulletList>
      </LegalSection>

      <LegalSection title="Who can see what">
        <p>
          You choose who sees each list: only you (Personal), the followers you accepted (Network), every ListMates
          user (Public), or the members of a group (group lists). Other users can see your name, picture, bio,
          links and Public lists on your profile. Your email address is never shown to other users, except as
          described for meetings below.
        </p>
      </LegalSection>

      <LegalSection title="Google permissions and why we ask for them">
        <BulletList>
          <li>
            <strong>Your name, email address and picture</strong> (openid, email, profile): this is all that
            signing in asks for. We use it to sign you in and show who you are.
          </li>
          <li>
            <strong>Google Calendar events</strong> (calendar.events): only if you connect Google Calendar in{' '}
            <Link to="/settings" className="font-medium text-teal-dark underline">
              Settings
            </Link>
            . We use it only to create, update and delete events for your tasks that have a due date, and for group
            meetings you schedule. A task event holds the task's text
            and a link to its list. A meeting event holds its title and time and a Google Meet link, and the other
            group members are added as guests by email address, so Google sends them an invitation and the guests
            can see each other's addresses. We do not read your other calendar events.
          </li>
          <li>
            <strong>Gmail:</strong> ListMates never asks for access to your Gmail and never reads your email.
          </li>
        </BulletList>
        <p>
          You can disconnect Google Calendar at any time in Settings: we delete the token and ask Google to cancel
          our access. You can also remove ListMates' access on your{' '}
          <ExternalLink href="https://myaccount.google.com/permissions">Google Account permissions page</ExternalLink>.
          Calendar events we already created stay in your calendar until you delete them.
        </p>
      </LegalSection>

      <LegalSection title="Emails">
        <p>
          Emails come from ListMates' own sender account, not from yours: a message when a friend nudges you about a
          missed task, and your monthly report. You can turn these emails off in{' '}
          <Link to="/settings" className="font-medium text-teal-dark underline">
            Settings
          </Link>
          .
        </p>
      </LegalSection>

      <LegalSection title="AI and weather">
        <BulletList>
          <li>
            <strong>Break into steps:</strong> when you press it, the text of that one task goes to Groq, an AI
            provider, which suggests smaller steps.
          </li>
          <li>
            <strong>Monthly report:</strong> our code counts your activity (tasks created, completed and missed,
            nudges, games) and only those numbers go to Groq, which writes a short summary.
          </li>
          <li>
            Your notes, list titles, name and email address are never sent to an AI provider. If Groq is unavailable
            for a long time we may use Google's Gemini API instead, which would get the same data.
          </li>
          <li>
            <strong>Weather:</strong> our server asks Open-Meteo for the forecast in Baku. No personal data is sent.
          </li>
        </BulletList>
      </LegalSection>

      <LegalSection title="Cookies">
        <p>
          ListMates sets one login cookie that keeps you signed in for 7 days, and a short-lived cookie (10 minutes)
          during Google sign-in. There are no analytics, advertising or tracking cookies.
        </p>
      </LegalSection>

      <LegalSection title="No ads, nothing sold">
        <p>
          ListMates shows no ads. We do not sell your data or share it with anyone except the services named on this
          page, and only for the purposes described here.
        </p>
      </LegalSection>

      <LegalSection title="Where your data is kept">
        <p>
          Your data, including uploaded files, is stored in our database on our own server in Microsoft Azure, in the
          Austria East region. Our monitoring alerts (sent to the team on Telegram) contain only counts and error
          types, never personal data.
        </p>
      </LegalSection>

      <LegalSection title="Deleting your data">
        <p>
          To delete your account and everything linked to it, email <ContactLink /> from the address you sign in with.
          We will delete it and confirm by email.
        </p>
      </LegalSection>

      <LegalSection title="Google API Services User Data Policy">
        <p>
          ListMates' use and transfer of information received from Google APIs to any other app will adhere to the{' '}
          <ExternalLink href={USER_DATA_POLICY}>Google API Services User Data Policy</ExternalLink>, including the
          Limited Use requirements.
        </p>
      </LegalSection>

      <LegalSection title="Children">
        <p>ListMates is meant for university students and is not for children under 13.</p>
      </LegalSection>

      <LegalSection title="Changes">
        <p>
          If we change this policy, we will update it on this page and change the date at the top.
        </p>
      </LegalSection>
    </LegalPage>
  )
}
