FROM python:3.12.12-slim

# The driver is private to this disposable image, not a Core dependency.
RUN apt-get update && apt-get install -y --no-install-recommends \
        chromium-headless-shell fonts-liberation \
    && test -x /usr/bin/chromium-headless-shell \
    && python -m pip install --no-cache-dir --only-binary=:all: \
        playwright==1.56.0 greenlet==3.2.4 pyee==13.0.0 typing-extensions==4.15.0

ENV HOME=/tmp XDG_CONFIG_HOME=/tmp/config XDG_CACHE_HOME=/tmp/cache
WORKDIR /opt/guest
COPY worker.py .
USER 10001:10001
ENTRYPOINT ["python", "-I", "-B", "/opt/guest/worker.py"]
