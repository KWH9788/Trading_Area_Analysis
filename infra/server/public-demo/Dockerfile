FROM cloudflare/cloudflared:2026.11.1@sha256:e613aadbc2d9511785d2e67a86b0c8ac18dd63a3f9af0d06faf04cbfdcb35f2d AS tunnel
FROM python:3.12-slim-bookworm@sha256:34386ef0cb081344d7ec1c103ba398e6e9f64e9ab3a1509accc92a4e24a07258
COPY --from=tunnel /usr/local/bin/cloudflared /usr/local/bin/cloudflared
COPY proxy.py /app/proxy.py
USER 65532:65532
CMD ["python", "-u", "/app/proxy.py"]
