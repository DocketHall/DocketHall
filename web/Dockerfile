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

FROM node:26-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS builder
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31-alpine@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e
USER root
ARG OS_PATCH_STAMP=""
RUN apk update && apk upgrade --no-cache
# Each visitor takes two connections, one to them and one to the API. The image allows 1,024 per worker.
RUN sed -i 's/worker_connections  1024;/worker_connections  8192;/; 1i worker_rlimit_nofile 32768;' /etc/nginx/nginx.conf \
 && grep -q 'worker_connections  8192;' /etc/nginx/nginx.conf
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY security_headers.conf /etc/nginx/security_headers.conf
# The public pages' own copy, which the demo replaces to allow analytics.
COPY security_headers.conf /etc/nginx/page_headers.conf
COPY nginx_rate_limits.conf /etc/nginx/nginx_rate_limits.conf
COPY nginx_http_common.conf /etc/nginx/nginx_http_common.conf
COPY nginx_server_common.conf /etc/nginx/nginx_server_common.conf
COPY 05-trusted-proxies.sh /docker-entrypoint.d/05-trusted-proxies.sh
RUN chmod 0755 /docker-entrypoint.d/05-trusted-proxies.sh
COPY --from=builder /src/dist /usr/share/nginx/html
USER 101
EXPOSE 8080
