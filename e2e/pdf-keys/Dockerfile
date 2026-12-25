# Real PDF viewers on a virtual screen, for the keyboard tests: Chromium's own viewer, and Mozilla's Firefox.
FROM mcr.microsoft.com/playwright:v1.56.1-noble
RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb xdotool openbox x11-utils python3-pil python3-numpy python3-pypdf curl xz-utils >/dev/null
RUN curl -fsSL -o /tmp/ff.tar.xz "https://ftp.mozilla.org/pub/firefox/releases/145.0/linux-aarch64/en-US/firefox-145.0.tar.xz" \
    && tar -xf /tmp/ff.tar.xz -C /opt && rm /tmp/ff.tar.xz
