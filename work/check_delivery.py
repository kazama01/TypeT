"""Offline checks for ambiguous API outcomes and definitive rejections."""
from unittest.mock import patch
from openai import APITimeoutError,APIConnectionError
import httpx2
import routing

request=httpx2.Request('POST','https://example.invalid/')
with patch.object(routing,'configured_key',return_value='test'), \
     patch.object(routing,'api_client') as client, \
     patch.object(routing,'codex',return_value='{"parts":[]}') as codex:
    create=client.return_value.responses.create
    for error in (APITimeoutError(request=request),APIConnectionError(request=request),RuntimeError()):
        if type(error) is RuntimeError:error.status_code=503
        create.side_effect=error
        try:routing.deliver('codex','question',None,False)
        except routing.UncertainDelivery as exc:assert 'unknown' in str(exc)
        else:raise AssertionError('Expected an uncertain outcome')
        codex.assert_not_called()
    for status in (401,403,429):
        error=RuntimeError()
        error.status_code=status
        create.side_effect=error
        assert routing.deliver('codex','test',None,False)==([], 'Codex fallback')
    assert codex.call_count==3
print('PASS: no second submission after timeout, connection failure or server error')
