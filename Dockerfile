FROM eclipse-temurin:21-jre-alpine
RUN apk add --no-cache python3 py3-pytest py3-jsonschema fontconfig ttf-dejavu \
 && wget -qO /opt/mustang.jar https://github.com/ZUGFeRD/mustangproject/releases/download/core-2.27.0/Mustang-CLI-2.27.0.jar \
 && echo "731ec37f62048202ca28b0d05c4e66ec96363acd547ae0c39fec1d979a83bb70  /opt/mustang.jar" | sha256sum -c - \
 && adduser -D app
WORKDIR /auftrag
USER app
