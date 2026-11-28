#!/bin/sh
# Preview/commands only until production activation is explicitly authorized.
set -eu
action=${1:-check}
release=${2:-production-candidate}
case "$release" in *[!a-zA-Z0-9_.-]*) echo "Invalid release tag" >&2; exit 2;; esac
compose_file=filiauto/compose.production.yaml
case "$action" in
  check) docker compose -f "$compose_file" config --no-interpolate --quiet ;;
  monitor) docker stats --no-stream filiauto-production-backend-1 filiauto-production-worker-1 filiauto-production-frontend-1 ;;
  update|rollback)
    # Always fails closed in this preparation release. No pull/up or public bind occurs first.
    docker compose -f "$compose_file" --profile tools run --rm --no-deps maintenance python -m server.production_ops authorize
    FILIAUTO_RELEASE="$release" docker compose -f "$compose_file" up -d --no-build --wait
    ;;
  backup)
    docker compose -f "$compose_file" --profile tools run --rm --no-deps maintenance python -m server.production_ops authorize
    test -n "${3:-}" || { echo "Provide backup name and completed Firestore export gs:// reference" >&2; exit 2; }
    docker compose -f "$compose_file" stop frontend backend worker
    trap 'docker compose -f "$compose_file" up -d --no-build --wait' EXIT
    docker compose -f "$compose_file" --profile tools run --rm --no-deps maintenance python -m server.production_ops backup --name "$release" --export-id "$3" --writers-stopped
    ;;
  *) echo "Use check, monitor, update, rollback or backup" >&2; exit 2;;
esac
