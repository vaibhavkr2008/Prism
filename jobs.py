"""Bounded chat job queue for a single adapter process."""

import json
import logging
import os
import time
import uuid
from collections import deque
from threading import Condition, Thread

from live import LiveError


class Jobs:
    def __init__(self, run, workers=3, redis=None):
        self.run = run
        self.redis = redis
        self.workers = workers
        self.cv = Condition()
        self.jobs = {}
        self.queue = deque()
        self.prefix = "gemini4:jobs:"
        self.started = False
        self.stopped = False
        self.active = set()

    def get(self, job_id):
        if self.redis is not None:
            raw = self.redis.get(self.prefix + job_id)
            return json.loads(raw) if raw else None
        with self.cv:
            return self.jobs.get(job_id)

    def save(self, job):
        if self.redis is not None:
            self.redis.set(self.prefix + job["id"], json.dumps(job), ex=3600)
        else:
            self.jobs[job["id"]] = job

    def start(self):
        with self.cv:
            if self.started:
                return
            if self.redis is not None:
                for job_id in self.redis.lrange(self.prefix + "pending", 0, -1):
                    job = self.get(job_id)
                    if job and job["status"] == "queued":
                        self.queue.append(job_id)
                    else:
                        if job and job["status"] == "running":
                            job.pop("input", None)
                            self.save(
                                dict(job, status="failed", error="Worker interrupted.")
                            )
                        self.redis.lrem(self.prefix + "pending", 0, job_id)
            self.started = True
            for _ in range(self.workers):
                Thread(target=self.worker, daemon=True).start()

    def submit(self, payload):
        self.start()
        with self.cv:
            if len(self.queue) >= 128:
                raise LiveError("Job queue full.", 429)
            job = {
                "id": uuid.uuid4().hex,
                "status": "queued",
                "created": time.time(),
                "input": payload,
            }
            if self.redis is not None:
                with self.redis.pipeline() as pipe:
                    pipe.set(self.prefix + job["id"], json.dumps(job), ex=3600)
                    pipe.rpush(self.prefix + "pending", job["id"])
                    pipe.execute()
            else:
                self.save(job)
            self.queue.append(job["id"])
            self.cv.notify()
            return {"id": job["id"], "status": "queued"}

    def worker(self):
        while True:
            try:
                with self.cv:
                    self.cv.wait_for(lambda: self.queue or self.stopped, timeout=30)
                    if self.stopped:
                        return
                    if self.redis is None:
                        cutoff = time.time() - 3600
                        self.jobs = {
                            k: v for k, v in self.jobs.items() if v["created"] > cutoff
                        }
                    if not self.queue:
                        continue
                    job_id = self.queue[0]
                    job = self.get(job_id)
                    if not job:
                        if self.redis is not None:
                            self.redis.lrem(self.prefix + "pending", 0, job_id)
                        self.queue.popleft()
                        continue
                    payload = job["input"]
                    identity = (payload.get("project"), payload.get("session"))
                    if identity[1] and identity in self.active:
                        self.cv.wait(timeout=1)
                        continue
                    running = dict(job, status="running")
                    self.save(running)
                    self.queue.popleft()
                    if identity[1]:
                        self.active.add(identity)
                try:
                    result = self.run(payload)
                    final = dict(job, status="done", result=result)
                except LiveError as exc:
                    final = dict(job, status="failed", error=str(exc), code=exc.status)
                except Exception:
                    final = dict(
                        job, status="failed", error="Job processing failed.", code=500
                    )
                finally:
                    with self.cv:
                        self.active.discard(identity)
                        self.cv.notify_all()
                final.pop("input")
                # Retry storage independently so a Redis outage cannot replay generation.
                while not self.stopped:
                    try:
                        with self.cv:
                            self.save(final)
                            if self.redis is not None:
                                self.redis.lrem(self.prefix + "pending", 0, job_id)
                        break
                    except Exception:
                        logging.error(
                            "Unable to save job result. Retrying in two seconds."
                        )
                        time.sleep(2)
            except Exception:
                logging.error("Queue storage unavailable. Retrying in two seconds.")
                time.sleep(2)


def backend():
    url = os.getenv("LIVE_REDIS_URL")
    if not url:
        return None
    from redis import Redis

    return Redis.from_url(
        url, decode_responses=True, socket_timeout=3, socket_connect_timeout=3
    )
