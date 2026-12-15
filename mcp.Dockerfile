FROM e-rechnung
USER root
RUN apk add --no-cache py3-pip && python3 -m venv /venv && /venv/bin/pip install --no-cache-dir 'mcp>=1.10,<2'
WORKDIR /app
COPY invoice.py mcp_server.py ./
USER app
CMD ["/venv/bin/python", "mcp_server.py"]
