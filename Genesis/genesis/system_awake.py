import ctypes
import sys


ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def windows_execution_state():
    if sys.platform != "win32":
        return None
    api=ctypes.WinDLL("kernel32",use_last_error=True).SetThreadExecutionState
    api.argtypes=[ctypes.c_uint32]
    api.restype=ctypes.c_uint32
    return api


class SystemAwake:
    def __init__(self,api=None):
        self.api=api if api is not None else windows_execution_state()
        self.active=False
        self.failed=False

    def set_active(self,active):
        active=bool(active)
        if self.api is None or active==self.active:
            return
        flags=ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if active else 0)
        if self.api(flags):
            self.active=active
            self.failed=False
            print("Genesis | Windows automatic system sleep inhibited." if active else "Genesis | Windows automatic system sleep allowed.",flush=True)
        elif not self.failed:
            self.failed=True
            print("Genesis | Windows automatic sleep request failed; check the power settings.",flush=True)

    def close(self):
        self.set_active(False)

    def __enter__(self):
        return self

    def __exit__(self,*exc):
        self.close()
