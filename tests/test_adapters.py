import json

import httpx
import pytest

from forge.adapters import fetch, send_form
from forge.errors import WorkflowError

DESTINATION = "https://receiver.example/webhook"


@pytest.mark.parametrize("status", [204, 302, 503])
def test_webhook_is_single_attempt_with_forge_idempotency_key(status):
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(status, headers={"Location": "https://redirect.example/"})

    with httpx.Client(transport=httpx.MockTransport(reply), follow_redirects=True) as client:
        if status == 204:
            assert send_form(DESTINATION, {"form_id": "contact"}, "run-42", client) == 204
        else:
            with pytest.raises(WorkflowError) as error:
                send_form(DESTINATION, {"form_id": "contact"}, "run-42", client)
            assert error.value.code == "delivery_unknown"
    assert len(requests) == 1
    assert requests[0].method == "POST"
    assert requests[0].headers["Idempotency-Key"] == "run-42"
    assert json.loads(requests[0].content) == {"form_id": "contact"}


@pytest.mark.parametrize(
    ("status", "encoding", "code"),
    [(302, "identity", "source_http"), (200, "gzip", "source_encoding")],
)
def test_source_rejects_redirects_and_compressed_responses(status, encoding, code):
    requests = []

    def reply(request):
        requests.append(request)
        return httpx.Response(
            status, headers={"Location": "https://redirect.example/", "Content-Encoding": encoding}
        )

    with httpx.Client(transport=httpx.MockTransport(reply), follow_redirects=True) as client:
        with pytest.raises(WorkflowError) as error:
            fetch(DESTINATION, [DESTINATION], client)
    assert len(requests) == 1 and requests[0].headers["Accept-Encoding"] == "identity"
    assert error.value.code == code
