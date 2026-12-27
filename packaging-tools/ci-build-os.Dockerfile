# Debian 13 for both boot targets. APT verifies binary and source indices together.
FROM debian:trixie-slim@sha256:faa19aad47c2bab02ff384beff2e98af8a452d6a089015a639b502e123d48979
RUN sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/debian.sources \
 && apt-get -o Acquire::Retries=4 update \
 && DEBIAN_FRONTEND=noninteractive apt-get -o Acquire::Retries=4 install -y --no-install-recommends \
    ca-certificates curl python3 make xz-utils zstd cpio squashfs-tools e2fsprogs dosfstools mtools \
    grub-common grub-efi-amd64-bin grub-pc-bin device-tree-compiler kmod \
    sqv debian-archive-keyring binutils pkgconf patch clang-19 lld-19
