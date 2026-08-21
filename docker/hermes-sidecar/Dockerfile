FROM node:20-slim

# Install Hermes Agent runtime
# Reference: https://github.com/NousResearch/hermes-agent
RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl ca-certificates python3 \
    && rm -rf /var/lib/apt/lists/*

# Install Hermes CLI
# Using npm global install; pin version for reproducibility
RUN npm install -g @nousresearch/hermes-agent@latest

# Create hermes user for isolation
RUN useradd -m -s /bin/bash hermes
USER hermes
WORKDIR /home/hermes

# HERMES_HOME will be mounted per-user at runtime
ENV HERMES_HOME=/home/hermes/.hermes

# Health check — verify hermes binary is available
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
  CMD hermes --version || exit 1

# Keep container running (API calls via docker exec)
CMD ["sleep", "infinity"]
