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

# veraPDF (PDF/UA validator, GPLv3+/MPLv2+): only its Java archives are copied; Debian supplies the JRE.
FROM verapdf/cli@sha256:63368707c56282f201d51c04b6697e0f25ba80fae48a855955cecb31512f2d88 AS verapdf

FROM python:3.15-slim@sha256:0f67aa500f18586fe4e9bb124c4431661e28e5254fddab76027fc8b8fc751b8a AS base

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
    tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa \
    openjdk-21-jre-headless \
 && rm -rf /var/lib/apt/lists/*

COPY --from=verapdf /opt/verapdf/bin /opt/verapdf/bin
COPY --from=verapdf /opt/verapdf/verapdf /opt/verapdf/verapdf
ENV VERAPDF_BIN=/opt/verapdf/verapdf JAVA_OPTS="-Xmx512m"

# Hash-locked; regenerate with scripts/lock-requirements.sh
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

ARG DOCKETHALL_COMMIT=unknown
ENV DOCKETHALL_COMMIT=${DOCKETHALL_COMMIT}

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

# Each visitor's connection is an open file, and Docker allows a program 1,024 unless it asks for more.
CMD ["sh", "-c", "ulimit -n 65536 2>/dev/null; exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --timeout-keep-alive 15"]
