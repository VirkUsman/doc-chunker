#!/usr/bin/env bash
# Start a throwaway pgvector container on a random port, run the eval, remove the container.
set -euo pipefail
NAME="dc-eval-$$"
trap 'docker rm -f "$NAME" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$NAME" -e POSTGRES_USER=dc -e POSTGRES_PASSWORD=dc -e POSTGRES_DB=dc \
  -p 127.0.0.1::5432 pgvector/pgvector:pg16 >/dev/null
PORT=$(docker port "$NAME" 5432 | head -1 | sed 's/.*://')
for _ in $(seq 60); do
  docker exec "$NAME" pg_isready -U dc -d dc >/dev/null 2>&1 && break
  sleep 0.5
done
sleep 2
DATABASE_URL="postgresql://dc:dc@127.0.0.1:$PORT/dc" python -m doc_chunker.eval "$@"
