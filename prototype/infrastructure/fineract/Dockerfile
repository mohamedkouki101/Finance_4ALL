# Apache Fineract (develop build) + Mifos self-service plugins, all pinned.
#
# Why not the 1.16.1 release: Mifos Pay logs in through Fineract's self-service API
# (/v1/self/...). Apache moved that API out of Fineract core into the Mifos
# `selfservice-plugin` (https://github.com/openMF/selfservice-plugin), which is built and
# tested against Fineract's develop branch (`apache/fineract:develop`), ~800 commits newer
# than 1.16.1. The plugin also needs Mifos `savings-plugin` on the classpath.
#
# Pinned for reproducibility:
#   - Fineract image: develop build 23c0f7f3b8 (2026-12-04), by digest
#   - plugin JARs: exact timestamped snapshot files from Mifos' Artifactory, SHA-256 checked
# To upgrade: pick a newer `apache/fineract` commit tag + digest and newer snapshot files
# (see docs/setup-guide.md), then wipe and reload: `down -v`, `up -d --build`, seed loader.
#
# LOCAL PROTOTYPE ONLY. Not a production deployment.

FROM alpine:3.22 AS plugins
RUN apk add --no-cache curl
ARG MIFOS_REPO=https://mifos.jfrog.io/artifactory/libs-snapshot-local/community/mifos
ARG SELFSERVICE_JAR=selfservice-plugin-1.16.0-20261201.152609-66.jar
ARG SELFSERVICE_SHA256=01aeabb326edad59490c3b10eab54708b4a46c46491c7a48531bc5a246928a5f
ARG SAVINGS_JAR=savings-plugin-1.16.0-20261205.161251-58.jar
ARG SAVINGS_SHA256=a729ad54ab98b78dc25f1195685b13b82c83dc8d2d8af9d01b03fd58ffba2562
WORKDIR /plugins
RUN curl -fsSLo selfservice-plugin.jar "${MIFOS_REPO}/selfservice-plugin/1.16.0-SNAPSHOT/${SELFSERVICE_JAR}" \
 && curl -fsSLo savings-plugin.jar "${MIFOS_REPO}/savings-plugin/1.16.0-SNAPSHOT/${SAVINGS_JAR}" \
 && printf '%s  selfservice-plugin.jar\n%s  savings-plugin.jar\n' "${SELFSERVICE_SHA256}" "${SAVINGS_SHA256}" \
    | sha256sum -c -

FROM apache/fineract:23c0f7f3b8@sha256:0414e6e21b4520f5edd42caa572514a2c08a5be5a6fe5687ea5382d2f5202b0e
LABEL org.opencontainers.image.title="fineract develop + Mifos self-service (FINFORALL local prototype)"
# The official image puts /app/plugins/* on the classpath (as in the plugin's own compose file).
COPY --from=plugins /plugins/ /app/plugins/
