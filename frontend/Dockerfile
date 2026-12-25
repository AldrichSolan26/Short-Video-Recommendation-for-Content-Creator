# Production image for the Next.js frontend (plan.md, Deployment & Operations: 2 instances).
#
# NEXT_PUBLIC_* values are written into the JavaScript at build time, so they are build
# arguments, not run-time settings:
#
#   docker build -t trending-shorts-frontend \
#     --build-arg NEXT_PUBLIC_API_BASE_URL=https://api.example.com/api/v1 \
#     --build-arg NEXT_PUBLIC_PLAYER_DRIVER=youtube \
#     frontend
#
# Secrets are passed only when the container starts, never at build time:
#
#   docker run -p 3000:3000 -e AUTH_SECRET=... -e AUTH_URL=https://app.example.com \
#     -e AUTH_GOOGLE_ID=... -e AUTH_GOOGLE_SECRET=... trending-shorts-frontend
#
# The build uses the committed src/lib/api/schema.d.ts; run `pnpm gen:api` and commit the
# result after any change to contracts/openapi.yaml.

# --- Dependencies: install exactly what pnpm-lock.yaml lists ---
FROM node:22-alpine AS deps
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
# corepack provides the pnpm version named in package.json ("packageManager").
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

# --- Build: compile the app with the public settings baked in ---
FROM node:22-alpine AS build
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0 \
    NEXT_TELEMETRY_DISABLED=1
RUN corepack enable
WORKDIR /app

ARG NEXT_PUBLIC_API_BASE_URL
ARG NEXT_PUBLIC_PLAYER_DRIVER=youtube
ENV NEXT_PUBLIC_API_BASE_URL=$NEXT_PUBLIC_API_BASE_URL \
    NEXT_PUBLIC_PLAYER_DRIVER=$NEXT_PUBLIC_PLAYER_DRIVER

COPY --from=deps /app/node_modules ./node_modules
COPY . .
# public/ may not exist yet (the service worker is generated into it at build time, T164).
RUN mkdir -p public && pnpm build

# --- Runtime: only the standalone server, static files and public assets ---
FROM node:22-alpine AS runtime
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
WORKDIR /app

COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public

USER node
EXPOSE 3000
CMD ["node", "server.js"]
