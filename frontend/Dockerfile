FROM node:22-bookworm-slim AS builder
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1 MOLECULENS_FULL_STACK=1 API_INTERNAL_URL=http://api:8000
COPY frontend/package.json frontend/package-lock.json ./
RUN npm install --include=optional --no-audit --no-fund
COPY frontend/ ./
RUN node scripts/verify-connected.mjs && npm run prepare:science && npm run build

FROM node:22-bookworm-slim AS runner
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
RUN groupadd --system --gid 10001 nexus && useradd --system --uid 10001 --gid nexus nexus
COPY --from=builder --chown=nexus:nexus /app/.next/standalone ./
USER nexus
EXPOSE 3000
CMD ["node", "server.js"]
