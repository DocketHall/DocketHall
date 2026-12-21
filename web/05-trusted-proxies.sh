#!/bin/sh
# Copyright 2026 Ryan Hankins
# Licensed under the GNU Affero General Public License v3.0+
#
# Populate /tmp/trusted_proxy_geo.conf and /tmp/trusted_real_ip.conf at container
# startup so Nginx recognizes X-Forwarded-For and X-Forwarded-Proto from:
#   1. The container's Docker host-bridge default gateway IP (/32 or /128) ONLY
#      when TRUST_DOCKER_HOST_GATEWAY=true (safe when host port 8080 is bound to
#      127.0.0.1 or firewalled to loopback-only via dockethall-firewall.sh).
#   2. Any explicit trusted load-balancer / reverse-proxy IPs or CIDRs listed in
#      WEB_TRUSTED_PROXIES (comma or whitespace separated).

set -eu

GEO_CONF="/tmp/trusted_proxy_geo.conf"
REALIP_CONF="/tmp/trusted_real_ip.conf"

: > "$GEO_CONF"
: > "$REALIP_CONF"

is_valid_ipv4_or_cidr() {
  val="$1"
  case "$val" in
    */*/*|"") return 1 ;;
    */*)
      addr="${val%/*}"
      mask="${val#*/}"
      case "$mask" in
        ""|*[!0-9]*) return 1 ;;
      esac
      # Reject /0 wildcard trust; allow /1../32
      if [ "$mask" -lt 1 ] || [ "$mask" -gt 32 ]; then
        return 1
      fi
      ;;
    *)
      addr="$val"
      ;;
  esac
  if [ "$addr" = "0.0.0.0" ]; then
    return 1
  fi
  OLD_IFS="$IFS"
  IFS='.'
  # shellcheck disable=SC2086
  set -- $addr
  IFS="$OLD_IFS"
  if [ "$#" -ne 4 ]; then
    return 1
  fi
  for oct in "$1" "$2" "$3" "$4"; do
    case "$oct" in
      ""|*[!0-9]*) return 1 ;;
    esac
    if [ "$oct" -lt 0 ] || [ "$oct" -gt 255 ]; then
      return 1
    fi
  done
  return 0
}

is_valid_ipv6_or_cidr() {
  val="$1"
  case "$val" in
    *:*) ;;
    *) return 1 ;;
  esac
  case "$val" in
    */*/*|*[!0-9a-fA-F:./]*) return 1 ;;
    */*)
      addr="${val%/*}"
      mask="${val#*/}"
      case "$mask" in
        ""|*[!0-9]*) return 1 ;;
      esac
      if [ "$mask" -lt 1 ] || [ "$mask" -gt 128 ]; then
        return 1
      fi
      ;;
    *)
      addr="$val"
      ;;
  esac
  if [ -z "$addr" ] || [ "$addr" = "::" ]; then
    return 1
  fi
  return 0
}

SEEN=" "
add_trusted_entry() {
  entry="$1"
  [ -n "$entry" ] || return 0
  if ! is_valid_ipv4_or_cidr "$entry" && ! is_valid_ipv6_or_cidr "$entry"; then
    echo "ERROR: Invalid or wildcard proxy address in WEB_TRUSTED_PROXIES: '$entry'" >&2
    exit 1
  fi
  case "$SEEN" in
    *" $entry "*) return 0 ;;
  esac
  SEEN="${SEEN}${entry} "
  printf '%s 1;\n' "$entry" >> "$GEO_CONF"
  printf 'set_real_ip_from %s;\n' "$entry" >> "$REALIP_CONF"
}

if [ "${TRUST_DOCKER_HOST_GATEWAY:-false}" = "true" ]; then
  if command -v ip >/dev/null 2>&1; then
    for gw in $(ip route show default 2>/dev/null | awk '/^default via / {print $3}'); do
      # Strip any interface zone suffix (e.g., fe80::1%eth0)
      gw="${gw%%%*}"
      if is_valid_ipv4_or_cidr "$gw"; then
        add_trusted_entry "${gw}/32"
      fi
    done
    for gw6 in $(ip -6 route show default 2>/dev/null | awk '/^default via / {print $3}'); do
      gw6="${gw6%%%*}"
      case "$gw6" in
        fe80:*|FE80:*) continue ;;
      esac
      if is_valid_ipv6_or_cidr "$gw6"; then
        add_trusted_entry "${gw6}/128"
      fi
    done
  fi
fi

if [ -n "${WEB_TRUSTED_PROXIES:-}" ]; then
  cleaned="$(printf '%s' "$WEB_TRUSTED_PROXIES" | tr ',' ' ')"
  for tok in $cleaned; do
    add_trusted_entry "$tok"
  done
fi
