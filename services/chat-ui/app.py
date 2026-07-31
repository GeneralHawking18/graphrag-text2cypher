"""Thin Chainlit UI for the Knowledge Graph chatbot.

This module contains no AI logic and no database clients. It only calls
`chat-service` over HTTP (SSE for chat, plain GET for history) and renders
the results. All conversation state (LangGraph checkpoints, Mongo, Neo4j)
lives in `chat-service`; this process is stateless across restarts.

Thread-id / history-resume design
----------------------------------
Chainlit's `cl.user_session` is scoped to a single websocket connection and
is *not* preserved across a browser reload, so a naive "generate a UUID and
store it in user_session" scheme can never resume a thread after reload —
every fresh page load gets a fresh session and a fresh UUID.

Chainlit does not expose arbitrary URL query parameters to Python code
(the only documented query parameter, `?prompt=`, is handled entirely in
the frontend to pre-fill the input box; it never reaches the backend).
The one mechanism Chainlit *does* wire from the URL into the Python
session, independent of its optional data layer, is its built-in
`/thread/<uuid>` route: the frontend mirrors that route's `<uuid>` into
the `threadId` field of the Socket.IO connection handshake
(`auth.threadId`), and `chainlit.session.WebsocketSession.__init__` uses
that value to seed `session.thread_id` *before* `on_chat_start` runs -
this happens whether or not `@cl.on_chat_resume` is defined and whether
or not a data layer is configured. We verified this directly against a
running Chainlit server: connecting a raw Socket.IO client with
`auth={"threadId": "<id>", ...}` and no `on_chat_resume` handler produces
`cl.context.session.thread_id == "<id>"` inside `on_chat_start`, with no
error toast and no data-layer involvement.

So: to deliberately resume a thread, open `http://<host>/thread/<uuid>`
before sending the first message. `cl.context.session.thread_id` picks up
that id automatically; for a plain load of `/`, Chainlit generates a
fresh random UUID the same way. Either way we call
`GET /history/{thread_id}` once on chat start and replay whatever comes
back - a harmless no-op for a fresh thread, and the thing that makes
explicit resume work.

We deliberately do NOT define `@cl.on_chat_resume` or enable a Chainlit
data layer: the LangGraph/Mongo checkpointer inside chat-service is the
single source of truth for conversation state, and standing up a second
persistence layer here would duplicate that. `@cl.on_chat_resume` also
turns on a "Thread not found" toast in the frontend once a data layer is
missing, which we avoid entirely by leaving it undefined.

Residual limitation: a plain reload of `/` (no explicit `/thread/<uuid>`)
always starts a new thread. There is no supported way in this Chainlit
version to make a bare reload resume the previous thread without a data
layer.
"""

import json
import os

import httpx
import chainlit as cl

CHAT_SERVICE_URL = os.environ.get("CHAT_SERVICE_URL", "http://localhost:8002")


@cl.on_chat_start
async def on_chat_start():
    thread_id = cl.context.session.thread_id
    cl.user_session.set("thread_id", thread_id)

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(f"{CHAT_SERVICE_URL}/api/kg/history/{thread_id}")
            response.raise_for_status()
            history = response.json().get("messages", [])
    except httpx.HTTPError as exc:
        await cl.Message(
            content=f"⚠️ Could not load conversation history: {exc}",
            author="System",
        ).send()
        return

    for message in history:
        author = "You" if message["role"] == "human" else "Assistant"
        msg_type = "user_message" if message["role"] == "human" else "assistant_message"
        await cl.Message(content=message["content"], author=author, type=msg_type).send()


@cl.on_message
async def on_message(message: cl.Message):
    thread_id = cl.user_session.get("thread_id")
    answer = cl.Message(content="")
    await answer.send()

    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                f"{CHAT_SERVICE_URL}/api/kg/chat",
                json={"thread_id": thread_id, "question": message.content},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    event = json.loads(line[len("data: "):])

                    if event["type"] == "token":
                        await answer.stream_token(event["content"])
                    elif event["type"] == "citation":
                        async with cl.Step(name="Nguồn trích dẫn", type="tool") as step:
                            step.input = event["cypher_query"]
                            step.output = json.dumps(
                                event["query_result"], ensure_ascii=False, indent=2
                            )
                    elif event["type"] == "error":
                        await answer.stream_token(f"\n\n⚠️ {event['message']}")
    except httpx.HTTPError as exc:
        await answer.stream_token(f"\n\n⚠️ Could not reach chat-service: {exc}")

    await answer.update()
