FROM debian:bookworm-slim
COPY *.deb /tmp/ethorg.deb
RUN apt-get update && apt-get install -y --no-install-recommends /tmp/ethorg.deb && rm -rf /var/lib/apt/lists/* /tmp/ethorg.deb
RUN ! command -v python && ! command -v python3 && ! command -v uv
RUN /opt/ethorg/EthORG --self-test /tmp/standalone-report.json && grep -q '"frozen": true' /tmp/standalone-report.json
CMD ["cat", "/tmp/standalone-report.json"]
