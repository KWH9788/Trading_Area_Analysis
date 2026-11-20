FROM eclipse-temurin:21-jre-jammy AS java
FROM python:3.13-slim-bookworm
COPY --from=java /opt/java/openjdk /opt/java/openjdk
ENV PATH="/opt/java/openjdk/bin:${PATH}" PYTHONDONTWRITEBYTECODE=1
RUN pip install --no-cache-dir "psycopg[binary]==3.3.9" "shapely==2.1.2"
