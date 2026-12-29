from concurrent.futures import ThreadPoolExecutor
from threading import Event


class BackgroundJobs:
    def __init__(self):
        self.cancel_event = Event()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="genesis-report")

    def submit(self, function, *args, **kwargs):
        return self.executor.submit(function, *args, cancel_event=self.cancel_event, **kwargs)

    def close(self):
        self.cancel_event.set()
        self.executor.shutdown(wait=True, cancel_futures=True)
