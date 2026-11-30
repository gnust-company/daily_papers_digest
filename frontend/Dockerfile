# Build the SPA, then serve it with Caddy (plain HTTP + /api reverse proxy).
FROM node:22-alpine AS build
# "false" leaves the admin section out of this build too (ADMIN_ENABLED=false).
ARG VITE_ADMIN=true
ENV VITE_ADMIN=$VITE_ADMIN
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /src/dist /srv
