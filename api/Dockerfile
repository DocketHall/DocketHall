# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

FROM python:3.15-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XDG_CACHE_HOME=/tmp

WORKDIR /srv

ARG OS_PATCH_STAMP=""
RUN apt-get -o Acquire::Retries=3 -o Acquire::http::Pipeline-Depth=0 update \
 && apt-get -o Acquire::Retries=3 -o Acquire::http::Pipeline-Depth=0 upgrade -y --no-install-recommends \
 && apt-get -o Acquire::Retries=3 -o Acquire::http::Pipeline-Depth=0 install -y --no-install-recommends \
    libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
    libgdk-pixbuf-2.0-0 shared-mime-info fonts-liberation \
    tesseract-ocr tesseract-ocr-eng \
 && rm -rf /var/lib/apt/lists/*

# Hash-locked; regenerate with scripts/lock-requirements.sh
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

ARG CIVICDESK_COMMIT=unknown
ENV CIVICDESK_COMMIT=${CIVICDESK_COMMIT}

FROM base AS dev
COPY requirements-dev.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements-dev.txt

FROM base AS prod
RUN pip uninstall -y pip setuptools wheel || true \
 && rm -rf /usr/local/lib/python*/ensurepip /usr/local/lib/python*/site-packages/pip* /usr/local/lib/python*/site-packages/setuptools*

# Non-root user; pre-create the records dir so the named volume inherits ownership.
RUN useradd --system --uid 10001 app \
 && mkdir -p /data/records \
 && chown app:app /data/records

COPY app ./app

USER app
EXPOSE 8000

ENV FORWARDED_ALLOW_IPS="127.0.0.1,172.16.0.0/12"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--timeout-keep-alive", "15"]
