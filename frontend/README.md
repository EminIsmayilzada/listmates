# ListMates frontend

React + TypeScript (Vite), Tailwind CSS, shadcn/ui, TanStack Query and React Router.
The BlockNote editor is added with the list page.

## Run it

```bash
npm install
npm run dev
```

Open http://localhost:5173 (use `localhost`, not `127.0.0.1`, or the login cookie won't reach the app).
Start the backend first (`uvicorn app.main:app --reload` in `backend/`): during development
`vite.config.ts` proxies `/api` and `/health` to `http://localhost:8000`, so the cookie works without CORS.

## Other commands

- `npm run build`: type-check and build to `dist/` (CI runs this with `npm ci`).
- `npm run lint`: run oxlint.
- `npx shadcn@latest add <component>`: add a shadcn/ui component to `src/components/ui/`.

Import from `src/` with the `@/` alias, for example `import { Button } from '@/components/ui/button'`.
