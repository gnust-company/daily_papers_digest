# Worker image: dp-worker + the agent CLIs + headless Chromium for `dp check`.
FROM python:3.12-slim

ARG RUNNERS="kimi,claude"
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright

RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl git libatomic1 \
 && rm -rf /var/lib/apt/lists/*

# Claude Code (npm, needs Node 22)
RUN if echo "$RUNNERS" | grep -q claude; then \
      curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
      && apt-get install -y --no-install-recommends nodejs \
      && npm install -g @anthropic-ai/claude-code \
      && rm -rf /var/lib/apt/lists/* /root/.npm; \
    fi

# Kimi Code (single binary; official installer verifies the sha256). Binary goes to /opt/kimi,
# credentials later land in $HOME/.kimi-code inside the agent-home volume.
RUN if echo "$RUNNERS" | grep -q kimi; then \
      curl -fsSL https://code.kimi.com/kimi-code/install.sh \
        | env KIMI_INSTALL_DIR=/opt/kimi KIMI_NO_MODIFY_PATH=1 bash \
      && rm -rf /root/.kimi-code; \
    fi

WORKDIR /opt/dp
COPY pyproject.toml ./
COPY dp_worker ./dp_worker
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install '.[browser]' \
 && /opt/venv/bin/playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/*

ENV PATH=/opt/venv/bin:/opt/kimi/bin:$PATH
RUN useradd -m -d /home/agent -s /bin/bash -u 10002 agent && mkdir -p /work && chown agent:agent /work
USER agent
ENV HOME=/home/agent DP_WORK_DIR=/work
# Logins of the CLIs (~/.kimi-code, ~/.claude, ~/.claude.json) persist here.
VOLUME ["/home/agent"]
CMD ["dp-worker", "start"]
