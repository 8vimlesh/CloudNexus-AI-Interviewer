# Cloud Nexus frontend

React, TypeScript, and Vite. See the [repository README](../README.md) for local and production setup.

From `frontend/`, run `npm ci` and `npm run dev` for local development, or `npm run build` for a production build. The local Vite proxy forwards `/api` and `/ws` to FastAPI on port 8000.

For Vercel, set the project root to `frontend`, build with `npm run build`, and publish `dist`. Set `VITE_API_URL` to the backend origin without `/api/v1`; optionally set `VITE_WS_URL` to the backend WebSocket origin. `vercel.json` handles client-side route refreshes.

Source layout: `src/pages/` holds route views, `src/components/` shared UI and voice controls, `src/lib/` the API client and shared types, and `src/styles/` page and workspace styles.
