#!/usr/bin/env bash
# Runs the integration tests against awtrix-linux in containers of their own,
# which are removed afterwards. The arguments are passed to pytest:
#
#     tests/integration/run.sh --verbose
#
# The tests run on several workers of pytest-xdist, with one container for each,
# as the tests of one container take about 13 minutes. AWTRIX_INTEGRATION_WORKERS
# sets how many: the default is the number of processors, but at most 4, and 1
# runs the tests one after the other in one container. Every container needs
# memory and processor time, so a computer with little of either may need fewer.
# Each module of tests stays on one worker. A worker only talks to its container,
# whose address is its entry in AWTRIX_LINUX_URLS, so that no worker can change
# what another one reads.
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

cpus=$( (nproc || sysctl -n hw.ncpu) 2>/dev/null || echo 1)
default=$((cpus < 4 ? cpus : 4))
workers=${AWTRIX_INTEGRATION_WORKERS:-$default}
case $workers in
'' | *[!0-9]*)
    echo "AWTRIX_INTEGRATION_WORKERS must be a number from 1 to 16, not '$workers'" >&2
    exit 1
    ;;
esac
# Leading zeros do not make the number octal, and a long one does not overflow.
workers=${workers#"${workers%%[!0]*}"}
if [ -z "$workers" ] || [ "${#workers}" -gt 2 ] || [ "$workers" -gt 16 ]; then
    echo "AWTRIX_INTEGRATION_WORKERS must be a number from 1 to 16" >&2
    exit 1
fi

folder=$(cd "$(dirname "$0")" && pwd)
image=${AWTRIX_LINUX_IMAGE:-}
if [ -z "$image" ]; then
    image=awtrixng-awtrix-linux:local
    docker build --tag "$image" "$folder"
fi

# The names of the containers, which are known before they exist, so that a
# container that was only started is removed as well.
containers=
folder_of_urls=$(mktemp -d)

cleanup() {
    status=$?
    # Another signal, such as a second Ctrl-C, must not stop the removal.
    trap '' INT QUIT TERM
    # The waits for the containers that are still running end with the script.
    kill $(jobs -p) 2>/dev/null || true
    # What the program printed helps to find out why something failed.
    if [ "$status" -ne 0 ]; then
        for container in $containers; do
            docker logs "$container" >&2 || true
        done
    fi
    # Docker reacts to signals even if they are ignored. In a process group of
    # its own, it gets none from the terminal.
    set -m
    if [ -n "$containers" ]; then
        # shellcheck disable=SC2086 # The names have no blanks.
        docker rm --force $containers >/dev/null 2>&1 &
        wait "$!" || true
    fi
    rm -rf "$folder_of_urls"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 131' QUIT
trap 'exit 143' TERM

# Starts a container and writes its address to a file once it answers. It is
# published on a free port of the loopback address, so that no other computer
# can reach the program. The image is never downloaded: it was built above, or
# it was said to exist.
start() {
    local container=$1 file=$2 address url attempts=60
    docker run --detach --pull never --name "$container" \
        --publish 127.0.0.1::8080 "$image" >/dev/null

    # A container that has stopped has no port.
    address=$(docker port "$container" 8080/tcp 2>/dev/null) || {
        echo "awtrix-linux stopped before it answered" >&2
        return 1
    }
    url=http://${address%%$'\n'*}

    until curl --silent --fail --noproxy '*' --max-time 2 --output /dev/null \
        "$url/api/v1/version"; do
        running=$(docker inspect --format '{{.State.Running}}' "$container")
        if [ "$running" != true ]; then
            echo "awtrix-linux stopped before it answered" >&2
            return 1
        fi
        attempts=$((attempts - 1))
        if [ "$attempts" -eq 0 ]; then
            echo "awtrix-linux does not answer at $url" >&2
            return 1
        fi
        sleep 1
    done
    echo "$url" >"$file"
}

# All containers start at the same time.
pids=
for ((i = 0; i < workers; i++)); do
    containers="$containers awtrixng-integration-$$-$i"
done
i=0
for container in $containers; do
    start "$container" "$folder_of_urls/$i" &
    pids="$pids $!"
    i=$((i + 1))
done
for pid in $pids; do
    wait "$pid" || exit 1
done

urls=
for ((i = 0; i < workers; i++)); do
    urls=${urls:+$urls,}$(cat "$folder_of_urls/$i")
done

cd "$folder/../.."
if [ "$workers" -eq 1 ]; then
    # A list in the environment of the caller must not replace the container.
    AWTRIX_LINUX_URL=$urls AWTRIX_LINUX_URLS=$urls uv run pytest -m integration "$@"
else
    # Each module stays on one worker, as its tests may rely on what the
    # tests before them in the module left. The first address is also given in
    # the variable that a single container uses.
    AWTRIX_LINUX_URL=${urls%%,*} AWTRIX_LINUX_URLS=$urls \
        uv run pytest -m integration -n "$workers" --dist loadfile "$@"
fi
