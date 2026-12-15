# Locked-down image for the Docker verifier backend.
# Build: docker build -f docker/verifier.Dockerfile -t agenttrust-verifier:latest .
# The container is run with --network none --read-only --user 10001:10001
# and read-only mounts (see agenttrust/verifier.py build_docker_command).
FROM python:3.12-slim

RUN pip install --no-cache-dir "pytest>=8" \
    && useradd --uid 10001 --no-create-home verifier

USER 10001:10001
WORKDIR /tmp
