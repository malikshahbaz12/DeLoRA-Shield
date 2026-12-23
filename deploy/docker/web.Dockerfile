# The console of DeLoRA-Shield: the built files and Caddy, which serves them, passes /api to the API
# and ends TLS in server mode (ADR-024).
#
#   docker build -f deploy/docker/web.Dockerfile -t delora-shield-web .

FROM node:24.24.0-alpine@sha256:deb5d6677935319519001805859a80efb24b45a7e9e291f574809f3b938eba6f AS build
WORKDIR /src
COPY delora-dashboard/package.json delora-dashboard/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY delora-dashboard/ ./
# "/": the API is on the console's own address, behind the same web server.
ENV VITE_API_URL=/
RUN npx vite build && npx tsx scripts/image-files.ts /out

# The binary of the official image has a file capability for ports below 1024. The container drops
# every capability and listens on 8080 and 8443, so the plain copy (without it) is used.
FROM caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0 AS caddy
RUN cp /usr/bin/caddy /caddy

FROM alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
# Security updates since the base image was made.
RUN apk upgrade --no-cache --quiet
RUN adduser -D -H -u 10001 -G root -s /sbin/nologin delora \
 && mkdir -p /data /config && chown 10001:0 /data /config && chmod g=u /data /config
COPY --from=caddy /caddy /usr/bin/caddy
COPY --from=caddy /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY --from=caddy /etc/mime.types /etc/mime.types
COPY deploy/caddy/ /etc/caddy/
COPY --from=build /out/headers.caddy /etc/caddy/headers.caddy
COPY --from=build /src/dist /srv/console
ENV XDG_DATA_HOME=/data XDG_CONFIG_HOME=/config
ARG GIT_COMMIT=""
LABEL org.opencontainers.image.title="DeLoRA-Shield console" \
      org.opencontainers.image.revision=$GIT_COMMIT
USER 10001:0
EXPOSE 8080 8443
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=4 \
    CMD ["wget", "-q", "-O", "/dev/null", "http://127.0.0.1:2020/"]
CMD ["caddy", "run", "--adapter", "caddyfile", "--config", "/etc/caddy/local.Caddyfile"]
