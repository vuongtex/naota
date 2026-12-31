"""OpenAI's Responses API behind the Chat Completions tool loop.

OpenAI's thinking models take tools on /v1/chat/completions only while they do not think, and the
newest ones not at all (https://developers.openai.com/api/docs/models/gpt-6-luna, read 2026-12-31).
`ResponsesTransport` sits under `engine._cc_tool_loop` as an httpx transport: a Chat Completions
request goes out as a Responses request and the reply comes back in the shape the loop knows, so
limits, retries, the loop guard and trimming work as they do for every other card.

One instance serves one turn. It remembers the reasoning items the model sent next to its tool
calls and puts them back in front of the results, as OpenAI asks. Nothing is stored at OpenAI."""

import json

import httpx

import vision_input

_CHAT_PATH, _RESPONSES_PATH = '/chat/completions', '/responses'


def _message(role, content) -> dict:
    parts = vision_input.to_responses(content, 'assistant' if role == 'assistant' else 'user')
    return {'type': 'message', 'role': role, 'content': parts}


def _tools(offered) -> list:
    # `strict` left out would make this API tighten every schema by itself.
    return [{'type': 'function', 'strict': False, **(tool.get('function') or {})} for tool in offered]


def _tool_choice(choice):
    name = (choice.get('function') or {}).get('name') if isinstance(choice, dict) else ''
    return {'type': 'function', 'name': name} if name else choice


def _usage(counts) -> dict:
    counts = counts or {}
    return {
        'prompt_tokens': counts.get('input_tokens') or 0,
        'completion_tokens': counts.get('output_tokens') or 0,
    }


def _text_of(output) -> str:
    return ''.join(
        str(part.get('text') or part.get('refusal') or '')
        for item in output
        if item.get('type') == 'message'
        for part in item.get('content') or []
    )


def _sse(obj) -> bytes:
    return f'data: {json.dumps(obj, ensure_ascii=False)}\n\n'.encode()


class _Lines(httpx.AsyncByteStream):
    """A generator of byte chunks as an httpx body, closing the upstream request with it."""

    def __init__(self, chunks, client, upstream):
        self._chunks, self._client, self._upstream = chunks, client, upstream

    async def __aiter__(self):
        async for chunk in self._chunks:
            yield chunk

    async def aclose(self):
        await self._upstream.aclose()
        await self._client.aclose()


class ResponsesTransport(httpx.AsyncBaseTransport):
    streams = True  # tells the loop it may still ask for streamed rounds

    def __init__(self):
        self._rounds = {}  # id of a tool call -> every output item of the round that made it

    def request_body(self, chat) -> dict:
        """The Responses request for one Chat Completions request."""
        system, items, opening = [], [], True
        for message in chat.get('messages') or []:
            role, content = message.get('role'), message.get('content')
            if role == 'system' and opening:
                system.append(vision_input.content_text(content or ''))
                continue
            opening = False
            if role == 'tool':
                items.append(
                    {
                        'type': 'function_call_output',
                        'call_id': message.get('tool_call_id'),
                        'output': str(content or ''),
                    }
                )
            elif message.get('tool_calls'):
                items.extend(self._made_calls(message))
            elif content:
                items.append(_message(role, content))
        body = {
            'model': chat.get('model'),
            'input': items,
            'stream': bool(chat.get('stream')),
            'store': False,
            'include': ['reasoning.encrypted_content'],
        }
        if any(system):
            body['instructions'] = '\n\n'.join(filter(None, system))
        if chat.get('tools'):
            body['tools'] = _tools(chat['tools'])
        if chat.get('tool_choice'):
            body['tool_choice'] = _tool_choice(chat['tool_choice'])
        if chat.get('reasoning_effort'):
            body['reasoning'] = {'effort': chat['reasoning_effort']}
        for same in ('service_tier', 'parallel_tool_calls'):
            if same in chat:
                body[same] = chat[same]
        return body

    def _made_calls(self, message) -> list:
        """The input items of an assistant turn that called tools."""
        calls = message['tool_calls']
        arguments = {
            call.get('id'): (call.get('function') or {}).get('arguments') or '{}' for call in calls
        }
        original = self._rounds.get(calls[0].get('id'))
        if original:
            # The loop may have repaired the arguments, so its copy wins.
            return [
                {**item, 'arguments': arguments.get(item.get('call_id'), item.get('arguments'))}
                if item.get('type') == 'function_call'
                else item
                for item in original
            ]
        items = [_message('assistant', message['content'])] if message.get('content') else []
        for call in calls:
            name = (call.get('function') or {}).get('name')
            items.append(
                {
                    'type': 'function_call',
                    'call_id': call.get('id'),
                    'name': name,
                    'arguments': arguments[call.get('id')],
                }
            )
        return items

    def _tool_calls(self, output) -> list:
        calls, seen = [], set()
        for item in output:
            call_id = item.get('call_id')
            if item.get('type') != 'function_call' or call_id in seen:
                continue
            seen.add(call_id)
            function = {'name': item.get('name'), 'arguments': item.get('arguments') or '{}'}
            calls.append({'id': call_id, 'type': 'function', 'function': function})
            self._rounds[call_id] = output
        return calls

    def reply_body(self, answer) -> dict:
        """A finished Responses object as a Chat Completions body."""
        output = [item for item in answer.get('output') or [] if isinstance(item, dict)]
        message = {'role': 'assistant', 'content': _text_of(output) or None}
        calls = self._tool_calls(output)
        if calls:
            message['tool_calls'] = calls
        elif message['content'] is None and any(i.get('type') == 'reasoning' for i in output):
            message['reasoning'] = '...'  # thought and never answered: the loop has words for it
        finish = 'length' if answer.get('status') == 'incomplete' else 'stop'
        return {
            'id': answer.get('id'),
            'choices': [{'message': message, 'finish_reason': 'tool_calls' if calls else finish}],
            'usage': _usage(answer.get('usage')),
        }

    async def handle_async_request(self, request):
        chat = json.loads(await request.aread())
        body = self.request_body(chat)
        url = str(request.url).replace(_CHAT_PATH, _RESPONSES_PATH)
        headers = {
            'Authorization': request.headers.get('Authorization', ''),
            'Content-Type': 'application/json',
        }
        client = httpx.AsyncClient(timeout=httpx.Timeout(180, connect=15))
        kept = False
        try:
            upstream = await self._send(client, url, headers, body)
            if upstream.status_code == 200 and body['stream']:
                kept = True
                return httpx.Response(
                    200,
                    headers={'content-type': 'text/event-stream'},
                    stream=_Lines(self._relay(upstream), client, upstream),
                )
            content = await upstream.aread()
            passed_on = {
                name: value
                for name, value in upstream.headers.items()
                if name.lower() in ('content-type', 'retry-after')
            }
            if upstream.status_code != 200:
                return httpx.Response(upstream.status_code, content=content, headers=passed_on)
            answer = json.loads(content)
            if answer.get('status') == 'failed':
                failure = {'error': answer.get('error') or {'message': 'response failed'}}
                return httpx.Response(502, json=failure)
            return httpx.Response(200, json=self.reply_body(answer))
        finally:
            if not kept:
                await client.aclose()

    async def _send(self, client, url, headers, body):
        """One request; when the model does not know the thinking level it is asked once more with
        its own default, since a level must never cost the owner the answer."""
        while True:
            request = client.build_request('POST', url, headers=headers, json=body)
            upstream = await client.send(request, stream=True)
            if upstream.status_code != 400 or 'reasoning' not in body:
                return upstream
            said = (await upstream.aread()).decode('utf-8', 'replace').lower()
            if 'effort' not in said:
                return upstream
            body = {name: value for name, value in body.items() if name != 'reasoning'}

    async def _relay(self, upstream):
        """The Responses event stream as Chat Completions chunks."""
        finished, items, shown = None, [], False
        async for line in upstream.aiter_lines():
            if not line.startswith('data:'):
                continue
            try:
                event = json.loads(line[5:])
            except ValueError:
                continue
            kind = event.get('type')
            if kind == 'response.output_text.delta' and event.get('delta'):
                shown = True
                yield _sse({'choices': [{'delta': {'content': event['delta']}}]})
            elif kind == 'response.output_item.done':
                items.append(event.get('item') or {})
            elif kind in ('response.completed', 'response.incomplete'):
                finished = event.get('response') or {}
                break
            elif kind in ('response.failed', 'error'):
                failure = (event.get('response') or {}).get('error') or event.get('error') or event
                yield _sse({'error': _failure(failure)})
                return
        if finished is None:
            yield _sse({'error': {'code': 503, 'message': 'the reply was cut off'}})
            return
        whole = self.reply_body({**finished, 'output': finished.get('output') or items})
        choice = whole['choices'][0]
        delta = {k: v for k, v in choice['message'].items() if k not in ('role', 'content')}
        if not shown and choice['message']['content']:
            delta['content'] = choice['message']['content']
        if 'tool_calls' in delta:
            delta['tool_calls'] = [
                {**call, 'index': index} for index, call in enumerate(delta['tool_calls'])
            ]
        yield _sse(
            {
                'id': whole['id'],
                'choices': [{'delta': delta, 'finish_reason': choice['finish_reason']}],
                'usage': whole['usage'],
            }
        )
        yield b'data: [DONE]\n\n'


_BUSY_CODES = {'rate_limit_exceeded': 429, 'server_error': 503, 'server_is_overloaded': 503}


def _failure(error) -> dict:
    """An in-stream error with a status the loop can judge (a busy server is tried again)."""
    fields = error if isinstance(error, dict) else {'message': str(error)}
    code = str(fields.get('code') or fields.get('type') or '')
    message = str(fields.get('message') or code or 'error')
    return {'code': _BUSY_CODES.get(code, 400), 'type': code, 'message': message}
