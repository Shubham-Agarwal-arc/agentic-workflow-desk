# Agentic Workflow Desk frontend

Next.js App Router client for the Python helpdesk API.

## Local setup

1. Copy .env.example to .env.local.
2. Install Node.js 22 or newer.
3. Run npm install.
4. Run npm run dev.

The UI uses Supabase email magic-link authentication. The publishable key is intentionally browser-visible; never add a database password, secret key, or server credential to NEXT_PUBLIC variables.

## Required environment variables

- NEXT_PUBLIC_SUPABASE_URL
- NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
- NEXT_PUBLIC_API_URL

The API must allow this frontend's exact origin in FRONTEND_ORIGINS. Supabase Auth's URL Configuration must also allow the frontend URL as a redirect URL.
