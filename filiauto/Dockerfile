FROM node:24-bookworm-slim AS frontend-base
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/tsconfig.json web/index.html web/vite.config.ts ./
COPY web/src/ src/

FROM frontend-base AS frontend
RUN chown -R node:node /build
USER node
CMD ["npm", "run", "dev"]

FROM frontend-base AS frontend-build
RUN npm run build

FROM node:24-bookworm-slim AS whatsapp-dependencies
ENV PUPPETEER_SKIP_DOWNLOAD=true
WORKDIR /opt/whatsapp
COPY whatsapp/package.json whatsapp/package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund

FROM caddy:2-alpine AS production-frontend
COPY --from=frontend-build /build/dist/ /srv/
COPY docker/production/Caddyfile /etc/caddy/Caddyfile
USER 10001:10001
CMD ["caddy", "run", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"]

FROM python:3.14-slim-bookworm AS web
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1 FILIAUTO_BIND=0.0.0.0 FILIAUTO_DATA=/data/app
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock \
    && apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 filiauto \
    && useradd --uid 10001 --gid 10001 --create-home filiauto \
    && mkdir -p /data/app && chown filiauto:filiauto /data /data/app
COPY server/ server/
COPY tests/ tests/
COPY --from=frontend-build /build/dist/ web/dist/
USER filiauto
CMD ["python", "-m", "server"]

FROM web AS whatsapp-worker
USER root
RUN apt-get update && apt-get install -y --no-install-recommends chromium \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /data/whatsapp && chown filiauto:filiauto /data/whatsapp && chmod 700 /data/whatsapp
COPY --from=whatsapp-dependencies /usr/local/bin/node /usr/local/bin/node
COPY --from=whatsapp-dependencies /opt/whatsapp/node_modules /opt/whatsapp/node_modules
ENV NODE_PATH=/opt/whatsapp/node_modules
COPY whatsapp/ /app/whatsapp/
USER filiauto
CMD ["python", "-m", "server.worker"]

FROM eclipse-temurin:21-jre-jammy AS emulators
ENV CI=true FIREBASE_EMULATORS_PATH=/opt/emulators
COPY --from=frontend-base /usr/local/bin/node /usr/local/bin/node
COPY --from=frontend-base /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && npm install --global firebase-tools@15.36.0 --no-audit --no-fund \
    && firebase setup:emulators:firestore && firebase setup:emulators:ui \
    && groupadd --gid 10001 filiauto \
    && useradd --uid 10001 --gid 10001 --create-home filiauto \
    && mkdir -p /state /app && chown filiauto:filiauto /state /app
WORKDIR /app
COPY docker/firebase.json firestore.rules ./
COPY docker/operational.indexes.json ./docker/operational.indexes.json
COPY docker/emulators.cjs ./
COPY docker/console-links.cjs docker/test-console-links.cjs ./
COPY docker/state-health.cjs docker/test-state-health.cjs ./
USER filiauto
CMD ["node", "emulators.cjs"]
