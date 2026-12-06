# syntax=docker/dockerfile:1.7
# AGRO SMART FACTORY — Web (Next.js PWA). NEXT_PUBLIC_* values are public by design: never put secrets there.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
ARG NEXT_PUBLIC_API_URL=/api/v1
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build && npm prune --omit=dev

FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
RUN addgroup -S asf && adduser -S asf -G asf
COPY --from=build --chown=asf:asf /app/package.json ./
COPY --from=build --chown=asf:asf /app/node_modules ./node_modules
COPY --from=build --chown=asf:asf /app/.next ./.next
COPY --from=build --chown=asf:asf /app/public ./public
COPY --from=build --chown=asf:asf /app/next.config.ts ./
USER asf
EXPOSE 3000
CMD ["npm", "run", "start"]
