# utils/client_proxy.py
"""
ClientProxy: runs a dedicated worker thread which CREATES the airsim.MultirotorClient
inside that thread and executes all functions on that client there. Other threads
enqueue calls and wait for the response. This prevents msgpackrpc/tornado IOLoop
from being started in multiple threads (the root cause of "IOLoop is already running").
"""

import threading
import queue
import traceback
import time

class ClientProxy:
    def __init__(self, client_factory=None, name="ClientProxy", max_queue_size=1000):
        """
        client_factory: a callable (no args) that returns the raw client (e.g., airsim.MultirotorClient)
                        If None, the worker will import airsim and build the client inside worker.
        """
        self._q = queue.Queue(maxsize=max_queue_size)
        self._resp_lock = threading.Lock()
        self._running = threading.Event()
        self._running.set()
        self._client_factory = client_factory
        self._worker = threading.Thread(target=self._worker_loop, name=name, daemon=True)
        self._worker.start()

    def _worker_loop(self):
        # Create the actual client inside this thread to avoid IOLoop cross-thread start.
        raw_client = None
        try:
            if self._client_factory:
                raw_client = self._client_factory()
            else:
                # import inside worker so everything lives in same thread
                import airsim
                raw_client = airsim.MultirotorClient()
        except Exception as e:
            # Put an initialization exception so callers know
            init_err = ("__init_error__", e, traceback.format_exc())
            # drain waiting requests with error
            while not self._q.empty():
                func, args, kwargs, resp_q = self._q.get()
                try:
                    resp_q.put((False, init_err), timeout=0.5)
                except Exception:
                    pass
                self._q.task_done()
            # wait for possible future stop
            while self._running.is_set():
                time.sleep(0.1)
            return

        while self._running.is_set():
            try:
                item = self._q.get(timeout=0.2)
            except Exception:
                continue
            func, args, kwargs, resp_q = item
            try:
                # If func is a string name, fetch from raw_client
                if isinstance(func, str):
                    fn = getattr(raw_client, func)
                else:
                    fn = func
                result = fn(*args, **kwargs)
                try:
                    resp_q.put((True, result), timeout=0.5)
                except Exception:
                    pass
            except Exception as e:
                tb = traceback.format_exc()
                try:
                    resp_q.put((False, (e, tb)), timeout=0.5)
                except Exception:
                    pass
            finally:
                try:
                    self._q.task_done()
                except Exception:
                    pass

    def call(self, func, *args, timeout=5.0, **kwargs):
        """
        Enqueue a call and wait for its result.
        func: either a callable (callable in worker thread) or a string method name (resolved against client)
        Returns (True, result) on success or (False, (exception, traceback_str)) on failure or timeout.
        """
        if not self._running.is_set():
            return False, RuntimeError("ClientProxy not running")
        resp_q = queue.Queue(maxsize=1)
        try:
            self._q.put((func, args, kwargs, resp_q), timeout=0.5)
        except Exception as e:
            return False, e
        try:
            ok, res = resp_q.get(timeout=timeout)
            return ok, res
        except Exception as e:
            return False, TimeoutError(f"ClientProxy call timeout ({e})")

    def stop(self, wait_seconds=0.5):
        self._running.clear()
        # allow the worker to exit
        self._worker.join(timeout=wait_seconds)
