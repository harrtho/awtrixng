#!/usr/bin/env bash
# Runs the integration tests against awtrix-linux in a container of its own,
# which is removed afterwards. The arguments are passed to pytest:
#
#     tests/integration/run.sh --verbose
#
# The image is built from the Dockerfile next to this script. To use an image
# that exists already, set AWTRIX_LINUX_IMAGE to its name.
set -euo pipefail
# With CDPATH, cd can go to another folder, and prints where it went.
unset CDPATH

for tool in curl docker uv; do
    if ! command -v "$tool" >/dev/null; then
        echo "run.sh needs $tool, which was not found" >&2
        exit 1
    fi
done

folder=$(cd "$(dirname "$0")" && pwd)
image=${AWTRIX_LINUX_IMAGE:-}
if [ -z "$image" ]; then
    image=awtrixng-awtrix-linux:local
    docker build --tag "$image" "$folder"
fi

container=awtrixng-integration-$$

cleanup() {
    status=$?
    # Another signal, such as a second Ctrl-C, must not stop the removal.
    trap '' INT QUIT TERM
    # What the program printed helps to find out why something failed.
    if [ "$status" -ne 0 ]; then
        docker logs "$container" >&2 || true
    fi
    # Docker reacts to signals even if they are ignored. In a process group of
    # its own, it gets none from the terminal.
    set -m
    docker rm --force "$container" >/dev/null 2>&1 &
    wait "$!" || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 131' QUIT
trap 'exit 143' TERM

# Published on a free port of the loopback address, so that no other computer
# can reach the program.
# The image is never downloaded: it was built above, or it was said to exist.
docker run --detach --pull never --name "$container" \
    --publish 127.0.0.1::8080 "$image" >/dev/null

stopped() {
    echo "awtrix-linux stopped before it answered" >&2
    exit 1
}

# A container that has stopped has no port.
address=$(docker port "$container" 8080/tcp 2>/dev/null) || stopped
url=http://$address

attempts=60
until curl --silent --fail --noproxy '*' --max-time 2 --output /dev/null \
    "$url/api/v1/version"; do
    running=$(docker inspect --format '{{.State.Running}}' "$container")
    [ "$running" = true ] || stopped
    attempts=$((attempts - 1))
    if [ "$attempts" -eq 0 ]; then
        echo "awtrix-linux does not answer at $url" >&2
        exit 1
    fi
    sleep 1
done

cd "$folder/../.."
AWTRIX_LINUX_URL=$url uv run pytest -m integration "$@"
