FROM --platform=$BUILDPLATFORM golang:1.27.5-bookworm@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e AS gitleaks
# renovate: datasource=github-releases depName=gitleaks/gitleaks
ARG GITLEAKS_VERSION=v8.30.1
ARG GITLEAKS_COMMIT=83d9cd684c87d95d656c1458ef04895a7f1cbd8e
ARG TARGETOS TARGETARCH
RUN git init /src && \
    git -C /src fetch --depth 1 https://github.com/gitleaks/gitleaks.git "${GITLEAKS_COMMIT}" && \
    git -C /src checkout --detach FETCH_HEAD
WORKDIR /src
RUN go get github.com/klauspost/compress@v1.21.0 golang.org/x/crypto@v0.62.0 golang.org/x/text@v0.45.0 github.com/andybalholm/brotli@v1.3.0 && \
    CGO_ENABLED=0 GOOS=$TARGETOS GOARCH=$TARGETARCH go build -trimpath \
      -ldflags "-s -w -X github.com/zricethezav/gitleaks/v8/version.Version=${GITLEAKS_VERSION}" \
      -o /out/gitleaks .

FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv

FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd AS ci-tools

ARG TARGETARCH

# renovate: datasource=github-releases depName=google/go-containerregistry
ARG CRANE_VERSION=v0.22.1
ARG CRANE_SHA256_AMD64=0ab7a1d6932a213aed964ce97666c3077fe691c8606413674a8b3e0b9ec4cda0
ARG CRANE_SHA256_ARM64=898c0cff975f898a33e8c4580bdafb0e7c02c7faa33374e946762f97c4ab7110
# renovate: datasource=github-releases depName=google/osv-scanner
ARG OSV_SCANNER_VERSION=v2.8.1
ARG OSV_SCANNER_SHA256_AMD64=57f5f728d1d2e5fe74c38e9e900d3ce707316b206360cfc3a798eb997d183b1f
ARG OSV_SCANNER_SHA256_ARM64=883a9bd165b837e92a745ec87d7a307d663420009f553d1a78415a399a7d63fc
# renovate: datasource=github-releases depName=kubernetes/kubernetes
ARG KUBECTL_VERSION=v1.38.0
ARG KUBECTL_SHA256_AMD64=1926169e7cc6b4db41157ea544fb523ef2bf610602d2685839e5628fea9c6cdd
ARG KUBECTL_SHA256_ARM64=221b7e17e75568a6b65f8c73e8c2db5392784c0083328b83e9c80e603817eee0
# renovate: datasource=github-releases depName=kubernetes-sigs/kustomize extractVersion=kustomize/(?<version>.+)
ARG KUSTOMIZE_VERSION=v5.8.3
ARG KUSTOMIZE_SHA256_AMD64=cb9e31198d3f63b44848bd0afc4c8efc56e6cfef9c93a4a39a211940e6decd61
ARG KUSTOMIZE_SHA256_ARM64=9867b76482cfc6d25b546abc1d2b5a32bd137505aba640649b4b378f64f6d68f
# renovate: datasource=github-releases depName=argoproj/argo-cd
ARG ARGOCD_VERSION=v3.6.7
ARG ARGOCD_SHA256_AMD64=ba0626c66c1edb9f2e0b19ed3bae641c9994c915abb586e3ff226a58bd19034b
ARG ARGOCD_SHA256_ARM64=073bd0bb7efd6c3d095aeed40b251e59146cec8cb29b75131a343c9679864bc4
# renovate: datasource=github-releases depName=cli/cli
ARG GH_CLI_VERSION=2.108.0
ARG GH_CLI_SHA256_AMD64=09e70fd99387e52be0194131aafbac111d3404970ccc0a936f77654bba5f691e
ARG GH_CLI_SHA256_ARM64=46bb1b078dc84ce817b6a14dc1eeb3e1d7c7e6c16f61a84b73ed8a2f4466df02
# renovate: datasource=github-releases depName=mikefarah/yq
ARG YQ_VERSION=v4.55.1
ARG YQ_SHA256_AMD64=6e92be74575f4a03255b0aff9f7fcba37071a26c955387d4f62ca21ed4e190e9
ARG YQ_SHA256_ARM64=69d0349df0e6b6bcedc7261d4672c09169505fbbbce277e4a20dcec8ee7580e9
# renovate: datasource=github-tags depName=docker/cli extractVersion=^v(?<version>.+)$
ARG DOCKER_VERSION=29.10.2
ARG DOCKER_SHA256_AMD64=6813af07af22b513006ef8c5a06ce9de8e19342274fdd300999ebd11ef5501d9
ARG DOCKER_SHA256_ARM64=99b00c61e432feedd1c723fb95c9d8b639e7d46948d527346764f467611d205f
# renovate: datasource=github-releases depName=docker/buildx
ARG BUILDX_VERSION=v0.39.1
ARG BUILDX_SHA256_AMD64=903090816da68f8bc1a2ff5346dd163a5adacfce4548d003c75df42cd47a9bf4
ARG BUILDX_SHA256_ARM64=05c88e0f9152825e609a1cdb391faf14d5f94d23d071eaecb87bae69d98da8b8
# renovate: datasource=github-releases depName=sigstore/cosign
ARG COSIGN_VERSION=v3.1.7
ARG COSIGN_SHA256_AMD64=51c91de4d1a42872db0067b48518175e8cb08f6c1d53c21bdc8cb1c552f53afe
ARG COSIGN_SHA256_ARM64=c84ae4e7cf6e53144927a255cc74f160d737d916332d2e78eec681ec33b90977
# renovate: datasource=github-releases depName=aquasecurity/trivy
ARG TRIVY_VERSION=v0.77.0
ARG TRIVY_SHA256_AMD64=c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6
ARG TRIVY_SHA256_ARM64=fd74c0251b136a68532f1cdbe38c3a52c2da1b4f11b0b81f643babfbc36ca595
# renovate: datasource=pypi depName=pre-commit
ARG PRE_COMMIT_VERSION=4.7.0
# renovate: datasource=pypi depName=pre-commit-hooks
ARG PRE_COMMIT_HOOKS_VERSION=6.0.0
# renovate: datasource=pypi depName=zizmor
ARG ZIZMOR_VERSION=1.33.1

RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq make python3 shellcheck && \
    rm -rf /var/lib/apt/lists/*

RUN case "$TARGETARCH" in \
      amd64) CRANE_ARCH=x86_64; SHA="$CRANE_SHA256_AMD64" ;; \
      arm64) CRANE_ARCH=arm64; SHA="$CRANE_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/crane.tar.gz \
      "https://github.com/google/go-containerregistry/releases/download/${CRANE_VERSION}/go-containerregistry_Linux_${CRANE_ARCH}.tar.gz" && \
    echo "${SHA}  /tmp/crane.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/crane.tar.gz -C /usr/local/bin crane && \
    chmod +x /usr/local/bin/crane && \
    rm -f /tmp/crane.tar.gz

RUN case "$TARGETARCH" in \
      amd64) SHA="$OSV_SCANNER_SHA256_AMD64" ;; \
      arm64) SHA="$OSV_SCANNER_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/osv-scanner \
      "https://github.com/google/osv-scanner/releases/download/${OSV_SCANNER_VERSION}/osv-scanner_linux_${TARGETARCH}" && \
    echo "${SHA}  /tmp/osv-scanner" | sha256sum -c - && \
    install -m 0755 /tmp/osv-scanner /usr/local/bin/osv-scanner && \
    rm -f /tmp/osv-scanner

RUN case "$TARGETARCH" in \
      amd64) SHA="$KUBECTL_SHA256_AMD64" ;; \
      arm64) SHA="$KUBECTL_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/kubectl \
      "https://dl.k8s.io/release/${KUBECTL_VERSION}/bin/linux/${TARGETARCH}/kubectl" && \
    echo "${SHA}  /tmp/kubectl" | sha256sum -c - && \
    install -m 0755 /tmp/kubectl /usr/local/bin/kubectl && \
    rm -f /tmp/kubectl

RUN case "$TARGETARCH" in \
      amd64) SHA="$KUSTOMIZE_SHA256_AMD64" ;; \
      arm64) SHA="$KUSTOMIZE_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/kustomize.tar.gz \
      "https://github.com/kubernetes-sigs/kustomize/releases/download/kustomize%2F${KUSTOMIZE_VERSION}/kustomize_${KUSTOMIZE_VERSION}_linux_${TARGETARCH}.tar.gz" && \
    echo "${SHA}  /tmp/kustomize.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/kustomize.tar.gz -C /usr/local/bin kustomize && \
    chmod +x /usr/local/bin/kustomize && \
    rm -f /tmp/kustomize.tar.gz

RUN case "$TARGETARCH" in \
      amd64) SHA="$ARGOCD_SHA256_AMD64" ;; \
      arm64) SHA="$ARGOCD_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/argocd \
      "https://github.com/argoproj/argo-cd/releases/download/${ARGOCD_VERSION}/argocd-linux-${TARGETARCH}" && \
    echo "${SHA}  /tmp/argocd" | sha256sum -c - && \
    install -m 0755 /tmp/argocd /usr/local/bin/argocd && \
    rm -f /tmp/argocd

RUN case "$TARGETARCH" in \
      amd64) SHA="$GH_CLI_SHA256_AMD64" ;; \
      arm64) SHA="$GH_CLI_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/gh.tar.gz \
      "https://github.com/cli/cli/releases/download/v${GH_CLI_VERSION}/gh_${GH_CLI_VERSION}_linux_${TARGETARCH}.tar.gz" && \
    echo "${SHA}  /tmp/gh.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/gh.tar.gz --strip-components=2 -C /usr/local/bin "gh_${GH_CLI_VERSION}_linux_${TARGETARCH}/bin/gh" && \
    chmod +x /usr/local/bin/gh && \
    rm -f /tmp/gh.tar.gz

RUN case "$TARGETARCH" in \
      amd64) SHA="$YQ_SHA256_AMD64" ;; \
      arm64) SHA="$YQ_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/yq \
      "https://github.com/mikefarah/yq/releases/download/${YQ_VERSION}/yq_linux_${TARGETARCH}" && \
    echo "${SHA}  /tmp/yq" | sha256sum -c - && \
    install -m 0755 /tmp/yq /usr/local/bin/yq && \
    rm -f /tmp/yq

COPY --from=gitleaks /out/gitleaks /usr/local/bin/gitleaks
COPY --from=rhysd/actionlint:1.7.12@sha256:b1934ee5f1c509618f2508e6eb47ee0d3520686341fec936f3b79331f9315667 /usr/local/bin/actionlint /usr/local/bin/actionlint

RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    export UV_TOOL_DIR=/opt/uv-tools UV_TOOL_BIN_DIR=/usr/local/bin UV_PYTHON=/usr/bin/python3 UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 && \
    uv tool install "pre-commit==${PRE_COMMIT_VERSION}" && \
    uv tool install "pre-commit-hooks==${PRE_COMMIT_HOOKS_VERSION}" && \
    uv tool install "zizmor==${ZIZMOR_VERSION}"

RUN case "$TARGETARCH" in \
      amd64) DOCKER_ARCH=x86_64; DOCKER_SHA="$DOCKER_SHA256_AMD64"; BUILDX_SHA="$BUILDX_SHA256_AMD64" ;; \
      arm64) DOCKER_ARCH=aarch64; DOCKER_SHA="$DOCKER_SHA256_ARM64"; BUILDX_SHA="$BUILDX_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/docker.tgz \
      "https://download.docker.com/linux/static/stable/${DOCKER_ARCH}/docker-${DOCKER_VERSION}.tgz" && \
    echo "${DOCKER_SHA}  /tmp/docker.tgz" | sha256sum -c - && \
    tar -xzf /tmp/docker.tgz -C /usr/local/bin --strip-components=1 docker/docker && \
    chmod +x /usr/local/bin/docker && \
    rm -f /tmp/docker.tgz && \
    mkdir -p /usr/local/lib/docker/cli-plugins && \
    curl -fsSL -o /tmp/docker-buildx \
      "https://github.com/docker/buildx/releases/download/${BUILDX_VERSION}/buildx-${BUILDX_VERSION}.linux-${TARGETARCH}" && \
    echo "${BUILDX_SHA}  /tmp/docker-buildx" | sha256sum -c - && \
    install -m 0755 /tmp/docker-buildx /usr/local/lib/docker/cli-plugins/docker-buildx && \
    rm -f /tmp/docker-buildx

RUN case "$TARGETARCH" in \
      amd64) SHA="$COSIGN_SHA256_AMD64" ;; \
      arm64) SHA="$COSIGN_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    curl -fsSL -o /tmp/cosign \
      "https://github.com/sigstore/cosign/releases/download/${COSIGN_VERSION}/cosign-linux-${TARGETARCH}" && \
    echo "${SHA}  /tmp/cosign" | sha256sum -c - && \
    install -m 0755 /tmp/cosign /usr/local/bin/cosign && \
    rm -f /tmp/cosign

RUN case "$TARGETARCH" in \
      amd64) TRIVY_ARCH=64bit; SHA="$TRIVY_SHA256_AMD64" ;; \
      arm64) TRIVY_ARCH=ARM64; SHA="$TRIVY_SHA256_ARM64" ;; \
      *) echo "unsupported arch: $TARGETARCH" >&2; exit 1 ;; \
    esac && \
    TRIVY_STRIPPED=$(echo "$TRIVY_VERSION" | sed 's/^v//') && \
    curl -fsSL -o /tmp/trivy.tar.gz \
      "https://github.com/aquasecurity/trivy/releases/download/${TRIVY_VERSION}/trivy_${TRIVY_STRIPPED}_Linux-${TRIVY_ARCH}.tar.gz" && \
    echo "${SHA}  /tmp/trivy.tar.gz" | sha256sum -c - && \
    tar -xzf /tmp/trivy.tar.gz -C /usr/local/bin trivy && \
    chmod +x /usr/local/bin/trivy && \
    rm -f /tmp/trivy.tar.gz

COPY policy_check.py /usr/local/bin/policy-check
COPY osv_gate.py /usr/local/bin/osv-gate

RUN groupadd -g 1001 runner && \
    useradd -u 1001 -g 1001 -m -s /bin/bash runner
USER 1001
