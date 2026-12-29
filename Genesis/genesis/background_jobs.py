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


def lower_worker_priority():
    import os
    import sys
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.SetPriorityClass.argtypes = (wintypes.HANDLE,wintypes.DWORD)
        kernel.SetPriorityClass.restype = wintypes.BOOL
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(),0x00004000):
            print("Genesis report worker: could not lower process priority",flush=True)
    elif hasattr(os,"nice"):
        try:
            os.nice(10)
        except OSError:
            pass


class ReportWorker:
    def __init__(self):
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context
        self.executor = ProcessPoolExecutor(max_workers=1,mp_context=get_context("spawn"),
                                            initializer=lower_worker_priority)

    def submit(self,function,*args,**kwargs):
        return self.executor.submit(function,*args,**kwargs)

    def close(self):
        self.executor.shutdown(wait=True,cancel_futures=False)
