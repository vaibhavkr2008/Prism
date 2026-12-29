"""One scheduler per local adapter process."""

import hashlib
import time
from collections import Counter, OrderedDict, deque
from concurrent.futures import Future
from threading import Condition, Lock

from live import LiveError


class Scheduler:
    def __init__(self, limit=65000, concurrency=3, clock=time.monotonic):
        self.limit = limit
        self.concurrency = concurrency
        self.clock = clock
        self.condition = Condition()
        self.ledger = deque()
        self.reserved = 0
        self.waiters = deque()
        self.active = 0
        self.cooldown = 0
        self.metrics = Counter()

    def used(self):
        now = self.clock()
        while self.ledger and now - self.ledger[0][0] >= 60:
            self.ledger.popleft()
        return sum(cost for _, cost in self.ledger)

    def snapshot(self):
        with self.condition:
            return dict(
                self.metrics,
                tpm=self.limit,
                used=self.used(),
                reserved=self.reserved,
                running=self.active,
                waiting=len(self.waiters),
                cooldown_seconds=round(max(0, self.cooldown - self.clock()), 2),
            )

    def reserve(self, cost, wait):
        if cost > self.limit:
            raise LiveError(
                "Request exceeds the minute budget. Reduce the prompt.", 413
            )
        end = self.clock() + wait
        ticket = object()
        with self.condition:
            self.waiters.append(ticket)
            try:
                while True:
                    now = self.clock()
                    total = self.used() + self.reserved + cost
                    if (
                        self.waiters[0] is ticket
                        and self.active < self.concurrency
                        and now >= self.cooldown
                        and total <= self.limit
                    ):
                        self.active += 1
                        self.reserved += cost
                        return
                    if now >= end:
                        raise LiveError(
                            "Queue wait expired. Retry later or use /jobs.", 429
                        )
                    wake = end
                    if self.cooldown > now:
                        wake = min(wake, self.cooldown)
                    if total > self.limit and self.ledger:
                        wake = min(wake, self.ledger[0][0] + 60)
                    self.condition.wait(max(0, wake - now))
            finally:
                self.waiters.remove(ticket)
                self.condition.notify_all()

    def run(self, fn, prompt, instruction, wait, extra=0):
        # Include the Live setup overhead, expected answer and any reused history.
        cost = 4800 + (len(prompt.encode()) + len(instruction.encode())) // 3 + extra
        self.reserve(cost, wait)
        started = self.clock()
        charged = cost
        try:
            result, usage = fn(prompt, instruction)
            reported = usage.get("totalTokenCount")
            charged = reported or cost + len(result.encode()) // 3
            with self.condition:
                self.metrics["completed"] += 1
                self.metrics["estimated"] += int(not reported)
            return result, usage
        except LiveError as exc:
            with self.condition:
                self.metrics["errors"] += 1
                if exc.status == 429:
                    self.cooldown = self.clock() + 60
            raise
        finally:
            with self.condition:
                self.reserved -= cost
                self.active -= 1
                self.ledger.append((self.clock(), charged))
                self.metrics["last_upstream_ms"] = round(
                    (self.clock() - started) * 1000, 2
                )
                self.condition.notify_all()


class Replies:
    """Opt-in exact matching, scoped to the full effective prompt."""

    def __init__(self):
        self.lock = Lock()
        self.entries = OrderedDict()
        self.pending = {}
        self.hits = self.joined = 0

    def get(self, prompt, instruction, ttl, compute):
        key = hashlib.sha256(
            (str(len(prompt)) + ":" + prompt + instruction).encode()
        ).digest()
        with self.lock:
            entry = self.entries.get(key)
            if entry and time.monotonic() - entry[0] < min(ttl, entry[1]):
                self.entries.move_to_end(key)
                self.hits += 1
                return entry[2], entry[3], {}, "hit"
            leader = key not in self.pending
            future = self.pending.setdefault(key, Future())
            if not leader:
                self.joined += 1
        if not leader:
            output, artifact = future.result()
            return output, artifact, {}, "joined"
        try:
            output, artifact, usage = compute()
            if len(output) + len(artifact or "") <= 250000:
                with self.lock:
                    self.entries[key] = (time.monotonic(), ttl, output, artifact)
                    if len(self.entries) > 128:
                        self.entries.popitem(last=False)
            future.set_result((output, artifact))
            return output, artifact, usage, "miss"
        except BaseException as exc:
            future.set_exception(exc)
            raise
        finally:
            with self.lock:
                del self.pending[key]
