import time
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from fastapi.testclient import TestClient

import app
import jobs
from live import LiveError
from scheduler import Scheduler, Replies


class Tests(unittest.TestCase):
    def test_reservations_and_expiry(self):
        now = [0]
        budget = Scheduler(10000, 2, clock=lambda: now[0])
        budget.reserve(6000, 0)
        with self.assertRaises(LiveError):
            budget.reserve(4100, 0)
        budget.reserve(4000, 0)
        self.assertEqual(budget.snapshot()["reserved"], 10000)
        ledger = Scheduler(clock=lambda: now[0])
        ledger.run(lambda *_: ("hi", {"totalTokenCount": 5800}), "", "", 0)
        now[0] = 59
        self.assertEqual(ledger.snapshot()["used"], 5800)
        now[0] = 60
        self.assertEqual(ledger.snapshot()["used"], 0)

    def test_wait_release_and_429(self):
        budget = Scheduler(10000, 2)
        budget.ledger.append((time.monotonic() - 59.9, 7000))
        with self.assertRaises(LiveError) as error:
            budget.run(lambda *_: ("hi", {}), "q", "", 0)
        self.assertEqual(error.exception.status, 429)

        def throttle(*_):
            raise LiveError("quota", 429)

        with self.assertRaises(LiveError):
            budget.run(throttle, "q", "", 1)
        self.assertGreater(budget.snapshot()["cooldown_seconds"], 0)
        self.assertEqual(budget.snapshot()["running"], 0)

    def test_parallel_and_deduplication(self):
        barrier = threading.Barrier(2, timeout=3)

        def upstream(prompt, instruction):
            barrier.wait()
            return prompt, {}

        scheduler = Scheduler(concurrency=2)
        with ThreadPoolExecutor(2) as pool:
            tasks = [pool.submit(scheduler.run, upstream, x, "", 0) for x in "ab"]
            self.assertEqual([f.result()[0] for f in tasks], list("ab"))
        replies = Replies()
        release = threading.Event()

        def compute():
            release.wait(2)
            return "abc", None, {}

        with ThreadPoolExecutor(2) as pool:
            tasks = [
                pool.submit(replies.get, "same", "", 60, compute) for _ in range(2)
            ]
            for _ in range(100):
                if replies.joined:
                    break
                time.sleep(0.005)
            release.set()
            self.assertCountEqual([f.result()[-1] for f in tasks], ["miss", "joined"])

    def test_python_and_cache(self):
        client = TestClient(app.app)
        body = {
            "messages": [{"role": "user", "content": "Function"}],
            "validate_as": "python",
            "cache_ttl": 30,
        }
        with (
            patch.object(app, "scheduler", Scheduler()),
            patch.object(app, "replies", Replies()),
            patch.object(
                app, "generate", side_effect=[("def bad(", {}), ("def ok(): pass", {})]
            ) as model,
        ):
            self.assertEqual(
                client.post("/v1/chat/completions", json=body).json()["cache"], "miss"
            )
            self.assertEqual(
                client.post("/v1/chat/completions", json=body).json()["cache"], "hit"
            )
            self.assertEqual(model.call_count, 2)

    def check_queue(self, redis=None):
        def run(payload):
            if payload.get("fail"):
                raise LiveError("Bad input", 400)
            return payload["text"]

        queue = jobs.Jobs(run, 2, redis)
        try:
            for body, expected in [
                ({"text": "hello"}, "done"),
                ({"fail": True}, "failed"),
            ]:
                job = queue.submit(body)
                for _ in range(100):
                    result = queue.get(job["id"])
                    if result["status"] in ("done", "failed"):
                        break
                    time.sleep(0.01)
                self.assertEqual(result["status"], expected)
                self.assertNotIn("input", result)
        finally:
            with queue.cv:
                queue.stopped = True
                queue.cv.notify_all()

    def test_upstream_throttle_retry_once(self):
        with (
            patch.object(
                app, "chat_result", side_effect=[LiveError("quota", 429), {"ok": True}]
            ) as run,
            patch.object(
                app.scheduler, "snapshot", return_value={"cooldown_seconds": 60}
            ),
        ):
            self.assertEqual(
                app.run_job({"messages": [{"role": "user", "content": "hello"}]}),
                {"ok": True},
            )
            self.assertEqual(run.call_count, 2)

    def test_local_queue(self):
        self.check_queue()

    def test_redis_queue(self):
        try:
            import fakeredis
        except ImportError:
            self.skipTest("Install fakeredis to test the Redis backend.")
        self.check_queue(fakeredis.FakeRedis(decode_responses=True))
