# ── Stage 1: Build ──────────────────────────────────────────────────────────
FROM node:22-alpine AS builder

WORKDIR /app
RUN corepack enable && corepack prepare pnpm@11.1.3 --activate

# Dependencies first, so source changes don't reinstall them
# pnpm-workspace.yaml carries allowBuilds: without it pnpm 11 stops on the dependencies' install scripts
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

# The API address is baked into the bundle at build time
ARG VITE_API_URL=http://localhost:8080
ENV VITE_API_URL=$VITE_API_URL

COPY . .
# In-browser speech: captions for Study Together calls and Interview Studio's answers (Moonshine, Silero VAD and the
# ONNX runtime, ~70 MB), and the interviewer's voice (Phonon 31m and one speaker, ~65 MB), served by this
# image so the browser never fetches them from Hugging Face or a CDN (docs/community/circle-video-calls.md). Kept if
# already in public/.
RUN node scripts/fetch-speech-models.mjs
RUN pnpm run build

# ── Stage 2: Serve ──────────────────────────────────────────────────────────
FROM nginx:alpine

# A template: nginx fills in CSP_CONNECT_SRC at start-up (compose sets it from the api and LiveKit addresses)
COPY nginx.conf /etc/nginx/templates/default.conf.template
ENV CSP_CONNECT_SRC="http://localhost:8080 ws://localhost:8080 ws://localhost:7880"
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80
