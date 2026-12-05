import { Link } from 'react-router-dom'

import { BulletList, ContactLink, ExternalLink, LegalPage, LegalSection } from '@/components/legal/LegalPage'

/** Public: linked from the login page and the app footer. */
export function TermsPage() {
  return (
    <LegalPage title="Terms of service">
      <p>
        ListMates is a student project. It was built by Group 7 (Emin Ismayilzade, Suleyman Abiyev and Ali
        Garashli) for the course CSCI 3509 Intro to Software Engineering at ADA University, Baku. By signing in you
        agree to these terms. Questions go to <ContactLink />.
      </p>

      <LegalSection title="The service">
        <BulletList>
          <li>ListMates is free. There are no paid plans and no ads.</li>
          <li>
            It is provided as it is, without any guarantee. As a student project it may be unavailable at times, and
            features may change. Keep your own copy of anything you can't afford to lose.
          </li>
          <li>You need a Google account to sign in.</li>
        </BulletList>
      </LegalSection>

      <LegalSection title="Your content">
        <BulletList>
          <li>
            What you write and upload stays yours. You let us store it and show it to the people your visibility
            settings allow: only you, your accepted followers, every ListMates user, or a group.
          </li>
          <li>Only upload what you have the right to share. Files can be images or PDFs of at most 10 MB.</li>
          <li>
            The{' '}
            <Link to="/privacy" className="font-medium text-teal-dark underline">
              Privacy policy
            </Link>{' '}
            explains what we store and who else sees it.
          </li>
        </BulletList>
      </LegalSection>

      <LegalSection title="Be kind">
        <p>Don't use ListMates to:</p>
        <BulletList>
          <li>harass, threaten or spam other people, including with nudges, comments or reminders;</li>
          <li>post anything illegal, hateful or sexually explicit, or anything that shares someone's private information;</li>
          <li>try to get into other people's accounts or lists, or to overload or break the service.</li>
        </BulletList>
        <p>We may remove content or accounts that break these rules.</p>
      </LegalSection>

      <LegalSection title="Google services">
        <p>
          If you connect Google Calendar, calendar events and Google Meet links are created in your Google account,
          so Google's own terms apply to them as well. You can disconnect Calendar in Settings, or remove ListMates'
          access on your{' '}
          <ExternalLink href="https://myaccount.google.com/permissions">Google Account permissions page</ExternalLink>.
        </p>
      </LegalSection>

      <LegalSection title="Ending your account">
        <p>
          You can stop using ListMates at any time. To have your account and data deleted, email <ContactLink />.
        </p>
      </LegalSection>

      <LegalSection title="Changes">
        <p>If we change these terms, we will update them on this page and change the date at the top.</p>
      </LegalSection>
    </LegalPage>
  )
}
