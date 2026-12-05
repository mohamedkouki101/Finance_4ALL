# Apache Fineract, built from the official Apache release binary.
#
# Why not `apache/fineract` from Docker Hub: Apache publishes only per-commit
# development images there (no release tags), so we pin a real release instead.
# The runtime base image matches Fineract 1.16.1's own Jib config
# (fineract-provider/build.gradle: azul/zulu-openjdk-alpine:25-jre-headless).
#
# LOCAL PROTOTYPE ONLY. Not a production deployment.

ARG FINERACT_VERSION=1.16.1

FROM alpine:3.22 AS fetch
ARG FINERACT_VERSION
# From https://archive.apache.org/dist/fineract/1.16.1/apache-fineract-bin-1.16.1.tar.gz.sha512
ARG FINERACT_SHA512=85fdb4b156520e5d13b74fc6f9c69873177e0ded02c9e5781bba627aa434997822bbd114a8224d4c50d948aa12ea12cf216230bbc1ab0472668969597109eb6d
RUN apk add --no-cache curl
WORKDIR /dl
RUN curl -fsSLo fineract.tar.gz \
      "https://archive.apache.org/dist/fineract/${FINERACT_VERSION}/apache-fineract-bin-${FINERACT_VERSION}.tar.gz" \
 && echo "${FINERACT_SHA512}  fineract.tar.gz" | sha512sum -c - \
 && tar -xzf fineract.tar.gz "apache-fineract-bin-${FINERACT_VERSION}/fineract-provider-${FINERACT_VERSION}.jar" \
 && mv "apache-fineract-bin-${FINERACT_VERSION}/fineract-provider-${FINERACT_VERSION}.jar" /dl/fineract-provider.jar \
 && rm -rf fineract.tar.gz "apache-fineract-bin-${FINERACT_VERSION}"

FROM azul/zulu-openjdk-alpine:25-jre-headless
ARG FINERACT_VERSION
LABEL org.opencontainers.image.title="fineract (FINFORALL local prototype)" \
      org.opencontainers.image.version="${FINERACT_VERSION}" \
      org.opencontainers.image.source="https://archive.apache.org/dist/fineract/${FINERACT_VERSION}/"
RUN addgroup -S -g 1000 fineract && adduser -S -u 1000 -G fineract fineract
WORKDIR /app
COPY --from=fetch /dl/fineract-provider.jar /app/fineract-provider.jar
USER fineract
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "/app/fineract-provider.jar"]
