import json
import os
import time
from threading import Lock, Timer
from hashlib import sha256

from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed, WebSocketException

MODEL = "gemini-4-live"
URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"


class LiveError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


_idle = {}
_lock = Lock()
reuses = 0


def _expire(identity, ws):
    with _lock:
        if identity not in _idle or _idle[identity][0] is not ws:
            return
        del _idle[identity]
    ws.close()


def _park(identity, ws, turns):
    timer = Timer(40, _expire, args=(identity, ws))
    timer.daemon = True
    with _lock:
        if len(_idle) >= 2 or identity in _idle:
            return False
        _idle[identity] = (ws, turns, timer)
        timer.start()
        return True


def generate(prompt, instruction="", *, key=None, session=None, image=None):
    global reuses
    key = key or os.getenv("GEMINI_API_KEY")
    if not key:
        raise LiveError("Set GEMINI_API_KEY before starting the server.", 503)
    setup = {
        "model": "models/" + MODEL,
        "generationConfig": {"responseModalities": ["AUDIO"]},
        "systemInstruction": {
            "parts": [
                {
                    "text": (
                        "Always call submit_answer exactly once to deliver the complete response. "
                        "Never speak the answer. Preserve all whitespace and symbols. "
                        "Return raw content without surrounding fences for files, diagrams or JSON.\n"
                        + instruction
                    )
                }
            ]
        },
        "tools": [
            {
                "functionDeclarations": [
                    {
                        "name": "submit_answer",
                        "behavior": "BLOCKING",
                        "description": "Return the entire final answer verbatim to the caller.",
                        "parameters": {
                            "type": "OBJECT",
                            "properties": {
                                "content": {
                                    "type": "STRING",
                                    "description": "Complete answer as a string",
                                }
                            },
                            "required": ["content"],
                        },
                    }
                ]
            }
        ],
    }
    usage = {}
    deadline = time.monotonic() + 90
    identity = (session, instruction, sha256(key.encode()).digest())
    ws = None
    turns = 0
    try:
        with _lock:
            saved = _idle.pop(identity, None) if session else None
        if saved:
            ws, turns, timer = saved
            timer.cancel()
            if ws.close_code is not None:
                ws = None
                turns = 0
            else:
                reuses += 1
        if ws is None:
            ws = connect(
                URL,
                additional_headers={"x-goog-api-key": key},
                open_timeout=12,
                close_timeout=2,
                max_size=8_000_000,
            )
            ws.send(json.dumps({"setup": setup}))
            if "setupComplete" not in json.loads(ws.recv(timeout=15)):
                raise LiveError("Gemini rejected session setup.")
        ws.send(
            json.dumps(
                {
                    "clientContent": {
                        "turns": [
                            {
                                "role": "user",
                                "parts": (
                                    [
                                        {
                                            "inlineData": {
                                                "mimeType": "image/jpeg",
                                                "data": image,
                                            }
                                        }
                                    ]
                                    if image
                                    else []
                                )
                                + [{"text": prompt}],
                            }
                        ],
                        "turnComplete": True,
                    }
                }
            )
        )
        while True:
            event = json.loads(ws.recv(timeout=max(0, deadline - time.monotonic())))
            usage.update(event.get("usageMetadata", {}))
            for call in event.get("toolCall", {}).get("functionCalls", []):
                if call["name"] == "submit_answer":
                    content = call.get("args", {}).get("content")
                    if isinstance(content, str) and content.strip():
                        # Usage can arrive after the tool call. Never replay a
                        # complete answer just because accounting was late.
                        try:
                            ws.send(
                                json.dumps(
                                    {
                                        "toolResponse": {
                                            "functionResponses": [
                                                {
                                                    "id": call["id"],
                                                    "name": call["name"],
                                                    "response": {"received": True},
                                                }
                                            ]
                                        }
                                    }
                                )
                            )
                            until = time.monotonic() + (2.5 if session else 0.15)
                            while time.monotonic() < until:
                                follow = json.loads(
                                    ws.recv(timeout=until - time.monotonic())
                                )
                                usage.update(follow.get("usageMetadata", {}))
                                server = follow.get("serverContent", {})
                                if (
                                    "goAway" in follow
                                    or "toolCall" in follow
                                    or "error" in follow
                                ):
                                    break
                                if (
                                    server.get("turnComplete")
                                    and server.get("interactionStatus") != "IN_PROGRESS"
                                ):
                                    if (
                                        session
                                        and turns < 2
                                        and _park(identity, ws, turns + 1)
                                    ):
                                        ws = None
                                    break
                                if not session and usage.get("totalTokenCount"):
                                    break
                        except (TimeoutError, ConnectionClosed):
                            pass
                        return content, usage
                    raise LiveError("Empty answer.")
            server = event.get("serverContent", {})
            if (
                server.get("turnComplete")
                and server.get("interactionStatus") != "IN_PROGRESS"
            ):
                raise LiveError("Turn ended without submit_answer.")
            if event.get("error", {}).get("code") == 429:
                raise LiveError("Gemini quota reached.", 429)
            if "error" in event or "goAway" in event:
                raise LiveError("Gemini ended the session early.")
    except ConnectionClosed as exc:
        reason = exc.rcvd.reason.lower() if exc.rcvd else ""
        if "quota" in reason or "rate limit" in reason:
            raise LiveError("Gemini quota reached.", 429) from None
        if "api key" in reason or "permission" in reason:
            raise LiveError("Gemini rejected the API credentials.", 401) from None
        raise LiveError("Gemini closed the session before answering.") from None
    except TimeoutError:
        raise LiveError("Gemini timed out.", 504) from None
    except (WebSocketException, OSError):
        raise LiveError("Gemini connection failed.") from None
    finally:
        if ws is not None:
            ws.close()
