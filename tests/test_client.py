"""Tests for what only the synchronous client does."""

import threading
from concurrent.futures import Future

import httpx
import pytest

from awtrixng import AwtrixClient, AwtrixError, ConnectionFailed
from awtrixng._requests.base import Operation, parse_ok
from tests.clients import Handler, error_answer, ok_answer

_OPERATION = Operation(method="GET", path="/api/v1/device", parse=parse_ok)


def _client(handler: Handler = ok_answer) -> AwtrixClient:
    return AwtrixClient("clock.invalid", transport=httpx.MockTransport(handler))


def _send_in_thread(client: AwtrixClient, operation: Operation[None]) -> Future[None]:
    """Send an operation in a thread of its own.

    A request that never ends fails the test, but does not keep it waiting: the
    thread is a daemon, unlike those of an executor.
    """
    result: Future[None] = Future()

    def send() -> None:
        try:
            client._send(operation)
        except AwtrixError as error:
            result.set_exception(error)
        else:
            result.set_result(None)

    threading.Thread(target=send, daemon=True).start()
    return result


def test_leaving_the_context_closes_the_client() -> None:
    with _client() as client:
        assert not client._http.is_closed

    assert client._http.is_closed


def test_context_closes_the_client_after_an_error() -> None:
    client = _client()

    with pytest.raises(KeyError), client:
        raise KeyError

    assert client._http.is_closed


def test_only_one_request_is_in_flight() -> None:
    first_arrived = threading.Event()
    second_arrived = threading.Event()
    release = threading.Event()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/first":
            first_arrived.set()
            release.wait(5)
        else:
            second_arrived.set()
        return ok_answer()

    first = Operation(method="GET", path="/first", parse=parse_ok)
    second = Operation(method="GET", path="/second", parse=parse_ok)
    with _client(handler) as client:
        first_result = _send_in_thread(client, first)
        assert first_arrived.wait(5)
        second_result = _send_in_thread(client, second)
        # The second request has to wait for the first one.
        arrived_early = second_arrived.wait(0.2)
        release.set()
        first_result.result(5)
        second_result.result(5)

    assert not arrived_early
    assert second_arrived.is_set()


def test_failed_request_lets_the_next_thread_send() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        raise httpx.ConnectError("refused", request=request)

    with _client(handler) as client:
        results = [_send_in_thread(client, _OPERATION) for _ in range(2)]
        errors = [result.exception(5) for result in results]

    assert [type(error) for error in errors] == [ConnectionFailed] * 2
    assert len(calls) == 2


def test_other_requests_are_sent_while_waiting_to_retry() -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        if paths == ["/busy"]:
            return error_answer(503, "serviceBusy")
        return ok_answer()

    busy = Operation(method="GET", path="/busy", parse=parse_ok)
    other = Operation(method="GET", path="/other", parse=parse_ok)
    with _client(handler) as client:

        def sleep(delay: float) -> None:
            _send_in_thread(client, other).result(5)

        client._sleep = sleep
        _send_in_thread(client, busy).result(10)

    assert paths == ["/busy", "/other", "/busy"]
