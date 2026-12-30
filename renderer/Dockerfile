FROM node:20-slim

RUN apt-get update && apt-get install -y \
    chromium \
    fonts-liberation \
    fonts-noto-color-emoji \
    fonts-freefont-ttf \
    ca-certificates \
    ffmpeg \
    curl \
    git \
    python3 \
    python3-pip \
    && rm -rf /var/lib/apt/lists/*

ENV PUPPETEER_EXECUTABLE_PATH=/usr/bin/chromium
ENV REMOTION_CHROME_FLAGS="--disable-dev-shm-usage --no-sandbox"
ENV CHROMIUM_FLAGS="--disable-dev-shm-usage --no-sandbox"

WORKDIR /app

# Volume mount points. /logs and /backups are created here as well as being bind
# mounts: the e2e stack (docker-compose.test.yml) publishes neither, and a
# writable directory in the image's own layer means both work there too, just
# without persistence.
RUN mkdir -p /data /jobs /output_videos /logs /backups

# ── Remotion project ──────────────────────────────────────────
COPY renderer/remotion/package*.json ./remotion/
WORKDIR /app/remotion
RUN npm ci

COPY renderer/remotion/ .

# ── Python API server ─────────────────────────────────────────
WORKDIR /app/api
COPY renderer/api/requirements.txt ./
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

COPY renderer/api/ .

# ── MCP server ────────────────────────────────────────────────
WORKDIR /app/mcp
COPY mcp/requirements.txt ./
RUN pip3 install --no-cache-dir --break-system-packages -r requirements.txt

# ── Word timings for a speech server of the install's own (TMDEV-271) ──
# A self-hosted speech server (Chatterbox) returns audio and no timings, so
# tubematic_core/speech_server.py times the words of such a voicing with Vosk
# (in mcp/requirements.txt) and this small English model, a 40 MB download, Apache
# 2.0. Fetched by hash, so a changed file fails the build, and loaded once here
# so a broken download does too. Without the folder a voicing still works: its
# words are then spread by length, which is about twice as far off.
ARG SPEECH_ALIGN_MODEL=vosk-model-small-en-us-0.15
ARG SPEECH_ALIGN_MODEL_SHA256=30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498
RUN curl -fsSL -o /tmp/align.zip "https://alphacephei.com/vosk/models/${SPEECH_ALIGN_MODEL}.zip" \
 && echo "${SPEECH_ALIGN_MODEL_SHA256}  /tmp/align.zip" | sha256sum -c - \
 && python3 -c "import zipfile; zipfile.ZipFile('/tmp/align.zip').extractall('/tmp/align')" \
 && mkdir -p /opt/tubematic \
 && mv "/tmp/align/${SPEECH_ALIGN_MODEL}" /opt/tubematic/speech-align-model \
 && rm -r /tmp/align.zip /tmp/align \
 && python3 -c "import vosk; vosk.SetLogLevel(-1); vosk.Model('/opt/tubematic/speech-align-model')"

# ── Sound effects engine (TMDEV-261) ──────────────────────────
# renderer/remotion/sound-tools/sfx_mix.py, run by the MCP server at submit_render. The earshot
# bank comes from a pinned GitHub archive, by hash and with --no-deps: the PyPI package named
# "earshot" is a different project, and earshot's own dependency list pulls torch for its
# audio-description models, which Tubematic does not use. Rendering two sounds at build time
# compiles numba's cache into the image, so the first submit does not pay for it.
COPY renderer/remotion/sound-tools/requirements.txt renderer/remotion/sound-tools/earshot.txt /tmp/sound/
RUN pip3 install --no-cache-dir --break-system-packages -r /tmp/sound/requirements.txt \
 && pip3 install --no-cache-dir --break-system-packages --no-deps -r /tmp/sound/earshot.txt \
 && python3 -c "from earshot.forge import bank; bank.render('knock/wood'); bank.render('swipe/glide')" \
 && rm -r /tmp/sound

COPY mcp/ .

# ── Code sandbox daemon (TMDEV-242) ───────────────────────────
# Run by the tubematic-sandbox service; stdlib only, imports tubematic_core
# from /app/lib below.
COPY sandbox/daemon.py /app/sandbox/daemon.py

# ── Shared library ────────────────────────────────────────────
# /app/lib rather than /app, and the difference matters: /app also holds api/,
# mcp/ and remotion/, so putting it on the path would make all of them
# importable as a side effect — including /app/mcp, which collides by name with
# the official MCP SDK that fastmcp imports. /app/lib holds exactly one package
# and therefore has no side effects to reason about.
#
# Copied late so editing it does not invalidate the npm ci layer above.
COPY tubematic_core/ /app/lib/tubematic_core/
# Beside the package, not inside it: version.py looks for VERSION in the
# package directory's parent, which is the repo root on the host and /app/lib
# here. Same rule, both contexts.
COPY VERSION /app/lib/VERSION
ENV PYTHONPATH=/app/lib

# ── Entrypoint ────────────────────────────────────────────────
COPY renderer/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

EXPOSE 4000
EXPOSE 4100

# One image, three services (TMDEV-87). entrypoint.sh does the shared DB
# permission setup and then execs whatever it is given, so each container runs
# exactly one foreground process. This CMD is the tubematic-api default;
# tubematic-mcp and tubematic-renderer override it via compose `command:`.
CMD ["/app/entrypoint.sh", "python3", "/app/api/server.py"]
