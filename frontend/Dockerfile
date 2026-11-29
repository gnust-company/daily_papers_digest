# Build the SPA (reader + admin) under the secret admin path, then serve it with Caddy
# (TLS for the API host + /api reverse proxy). The public reader lives on GitHub Pages.
FROM node:22-alpine AS build
ARG ADMIN_PATH
RUN test -n "$ADMIN_PATH" || (echo "ADMIN_PATH build arg is required" >&2; exit 1)
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN VITE_BASE="/${ADMIN_PATH}/" npm run build && rm -rf dist/mock

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/dist /srv
