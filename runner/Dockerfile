# GitHub's own runner image, plus Docker Compose, the only tool it lacks for deploy.sh.
FROM docker:29-cli@sha256:cc8dfc3346c62e18fef4a763004e6a4a09edbe23c2796b5a531bc416fea27439 AS docker

FROM ghcr.io/actions/actions-runner:2.339.1@sha256:c42d2486c3e48af611257202bf1616cceaa916d5b56d5a1c84a5a138d206e84f
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/lib/docker/cli-plugins/
COPY --chmod=755 entrypoint.sh /entrypoint.sh
USER root
RUN install -d -o runner -g runner -m 700 /registration
USER runner
ENTRYPOINT ["/entrypoint.sh"]
CMD ["run"]
