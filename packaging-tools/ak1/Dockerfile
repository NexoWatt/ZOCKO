FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN apt-get -o Acquire::Retries=4 update \
 && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=4 install -y --no-install-recommends \
    python3 zstd openssl xorriso squashfs-tools e2fsprogs binutils \
 && rm -rf /var/lib/apt/lists/*
ENV TZ=UTC LC_ALL=C TMPDIR=/work
WORKDIR /work
ENTRYPOINT ["bash", "/src/packaging-tools/ak1/build.sh"]
