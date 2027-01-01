import ctypes
import unittest
from unittest.mock import Mock, patch

from genesis.graphics_standby import (
    DISPLAY_STATUS_GUID, GraphicsStandby, WindowsDisplayState, X11DisplayState, display_off_value,
)


class GraphicsStandbyTests(unittest.TestCase):
    def make_window(self):
        window=Mock()
        window.getProperties.return_value.getMinimized.return_value=False
        return window

    def test_manual_persists_through_monitor_wake_and_minimize(self):
        window=self.make_window()
        monitor=Mock()
        monitor.off.return_value=False
        standby=GraphicsStandby(window,monitor)
        self.assertFalse(standby.update(0.))
        standby.toggle()
        self.assertTrue(standby.update(.1))
        self.assertTrue(standby.sleeping)
        window.setActive.assert_called_once_with(False)
        monitor.off.return_value=True
        window.getProperties.return_value.getMinimized.return_value=True
        self.assertFalse(standby.update(1.))
        monitor.off.return_value=False
        window.getProperties.return_value.getMinimized.return_value=False
        self.assertFalse(standby.update(2.))
        self.assertTrue(standby.sleeping)
        standby.toggle()
        self.assertTrue(standby.update(2.1))
        self.assertFalse(standby.sleeping)
        window.setActive.assert_called_with(True)
        standby.close()
        monitor.close.assert_called_once_with()

    def test_auto_reasons_are_combined(self):
        window=self.make_window()
        monitor=Mock()
        monitor.off.return_value=True
        standby=GraphicsStandby(window,monitor)
        self.assertTrue(standby.update(0.))
        self.assertEqual(standby.reason,"display standby")
        monitor.off.return_value=False
        window.getProperties.return_value.getMinimized.return_value=True
        self.assertFalse(standby.update(1.))
        self.assertTrue(standby.sleeping)
        window.getProperties.return_value.getMinimized.return_value=False
        self.assertTrue(standby.update(1.1))
        self.assertFalse(standby.sleeping)
        self.assertEqual(window.setActive.call_count,2)

    def test_polling_is_throttled_and_manual_without_monitor(self):
        window=self.make_window()
        probe=Mock()
        probe.off.return_value=False
        standby=GraphicsStandby(window,probe)
        for i in range(10):
            standby.update(i*.02)
        self.assertEqual(probe.off.call_count,1)
        standby.update(.5)
        self.assertEqual(probe.off.call_count,2)
        fallback=GraphicsStandby(window,detect=False)
        fallback.toggle()
        self.assertTrue(fallback.update(1.))
        fallback.toggle()
        self.assertTrue(fallback.update(1.1))

    def test_dpms_query_values(self):
        monitor=X11DisplayState.__new__(X11DisplayState)
        monitor.display=1
        monitor.xext=Mock()
        for level,enabled,expected in ((0,1,False),(1,1,True),(2,1,True),(3,1,True),(3,0,False),(5,1,False)):
            def query(display,power,state):
                power._obj.value=level
                state._obj.value=enabled
                return 1
            monitor.xext.DPMSInfo.side_effect=query
            self.assertEqual(monitor.off(),expected)

    def test_windows_power_notification_parsing(self):
        monitor=WindowsDisplayState.__new__(WindowsDisplayState)
        monitor._off=False
        monitor._common=Mock()
        monitor._common.DefSubclassProc.return_value=71
        for value,expected in ((0,True),(99,True),(2,False),(0,True),(1,False)):
            payload=DISPLAY_STATUS_GUID+(4).to_bytes(4,"little")+value.to_bytes(4,"little")
            memory=ctypes.create_string_buffer(payload)
            self.assertEqual(monitor._message(1,0x218,0x8013,ctypes.addressof(memory),0,0),71)
            self.assertEqual(monitor.off(),expected)
        other=ctypes.create_string_buffer(b"\0"*16+(4).to_bytes(4,"little")+b"\0"*4)
        monitor._message(1,0x218,0x8013,ctypes.addressof(other),0,0)
        self.assertFalse(monitor.off())
        self.assertIsNone(display_off_value(3))


if __name__=="__main__":
    unittest.main()
