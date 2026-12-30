# syntax=docker/dockerfile:1
ARG PYTHON_VERSION=3.13.18

# Stage 1: install the locked dependencies into a virtual environment.
FROM python:${PYTHON_VERSION}-slim-trixie AS build
WORKDIR /srv
RUN python -m venv --without-pip /venv
ENV PATH="/venv/bin:$PATH"
COPY requirements.txt .
RUN pip --python /venv install --no-cache-dir --require-hashes -r requirements.txt
COPY app/ app/

# Stage 2: lint and unit tests. Runs only with --target test.
FROM build AS test
COPY requirements-dev.txt pyproject.toml ./
RUN pip --python /venv install --no-cache-dir --require-hashes -r requirements-dev.txt
COPY tests/ tests/
RUN ruff check . && ruff format --check . && pytest --cov

# Stage 3: only what the application needs to run.
FROM python:${PYTHON_VERSION}-slim-trixie AS final
WORKDIR /srv
# The application never installs packages, and pip bundles libraries with known vulnerabilities.
RUN pip uninstall --yes --root-user-action=ignore pip \
    && useradd --system --uid 10001 --shell /usr/sbin/nologin app
ENV PATH="/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
COPY --from=build /venv /venv
COPY --from=build /srv/application app/
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --start-interval=1s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]
ENTRYPOINT ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Declared last: a new version or commit must not invalidate the layers above.
ARG APP_VERSION=dev
ARG GIT_COMMIT=unknown
ENV APP_VERSION=${APP_VERSION}
LABEL org.opencontainers.image.title="Hospital Management" \
      org.opencontainers.image.description="Hospital administration web application" \
      org.opencontainers.image.source="https://github.com/Bienvee3/HospitalManagement" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_COMMIT}"
