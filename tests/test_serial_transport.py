import unittest
from unittest.mock import patch
from calibration import serial_transport as transport


class TransportTests(unittest.TestCase):
    def test_missing_path_still_finds_windows_powershell(self):
        with patch.object(transport.shutil, 'which', return_value=None), patch.object(transport.Path, 'is_file', return_value=True):
            self.assertEqual(transport.bridge_tools(), ('/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe', '/usr/bin/wslpath'))

    def test_com_on_linux_never_falls_back_to_a_file(self):
        with patch.object(transport.sys, 'platform', 'linux'), patch.object(transport, 'windows_bridge_available', return_value=False), patch('serial.Serial') as serial:
            with self.assertRaisesRegex(OSError, 'порт Windows'):
                transport.open_port('COM1', baudrate=4800)
            serial.assert_not_called()

    def test_wsl_com_uses_bridge_and_normalizes_name(self):
        with patch.object(transport.sys, 'platform', 'linux'), patch.object(transport, 'windows_bridge_available', return_value=True), patch.object(transport, 'WindowsSerial') as bridge:
            transport.open_port(' com1 ', baudrate=4800)
            bridge.assert_called_once_with('COM1', baudrate=4800)

    def test_native_windows_and_linux_serial_still_work(self):
        for platform, port in [('win32','COM1'),('linux','/dev/ttyUSB0')]:
            with self.subTest(platform=platform), patch.object(transport.sys, 'platform', platform), patch('serial.Serial') as serial, patch.object(transport,'WindowsSerial') as bridge:
                transport.open_port(port, baudrate=4800)
                serial.assert_called_once_with(port, baudrate=4800)
                bridge.assert_not_called()
