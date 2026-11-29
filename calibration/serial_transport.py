"""Native serial or a read-only Windows COM bridge when running inside WSL."""
import base64
import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import threading

SCRIPT = Path(__file__).with_name('windows_serial.ps1')


def bridge_tools():
    # IDEs and service launchers may omit Windows directories from WSL PATH.
    powershell = shutil.which('powershell.exe')
    if not powershell:
        for drive in ('c', 'C'):
            candidate = Path(f'/mnt/{drive}/Windows/System32/WindowsPowerShell/v1.0/powershell.exe')
            if candidate.is_file():
                powershell = str(candidate)
                break
    converter = shutil.which('wslpath')
    if not converter and Path('/usr/bin/wslpath').is_file():
        converter = '/usr/bin/wslpath'
    return powershell, converter


def windows_bridge_available():
    return sys.platform != 'win32' and all(bridge_tools())


def command():
    powershell, converter = bridge_tools()
    if not powershell or not converter:
        raise OSError('Мост Windows недоступен: нужны powershell.exe и wslpath. Запустите приложение в Windows через start.cmd или включите взаимодействие WSL с Windows.')
    path = subprocess.check_output([converter, '-w', str(SCRIPT)], text=True).strip()
    return [powershell, '-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', path]


def available_ports():
    from serial.tools.list_ports import comports
    linux = [{'name': p.device, 'description': p.description, 'transport': 'local'} for p in comports()]
    result = {'ports': linux, 'windows_bridge': windows_bridge_available(), 'windows_error': None}
    if result['windows_bridge']:
        try:
            completed = subprocess.run(command()+['-Action', 'list'], capture_output=True, text=True, encoding='utf-8', timeout=20)
            if completed.returncode:
                raise OSError(completed.stderr.strip() or completed.stdout.strip())
            windows = json.loads(completed.stdout.lstrip('\ufeff'))['ports']
            result['ports'] = windows+linux
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            result['windows_error'] = str(exc)
    return result


class WindowsSerial:
    def __init__(self, port, baudrate, bytesize=8, parity='N', stopbits=1, **_):
        if not re.fullmatch(r'COM\d+', port, re.IGNORECASE):
            raise ValueError('Неверное имя Windows COM-порта.')
        self.queue, self.buffer, self.is_open = queue.Queue(), bytearray(), False
        self.process = subprocess.Popen(command()+['-Action', 'read', '-Port', port, '-Baud', str(int(baudrate)),
                                          '-Bits', str(int(bytesize)), '-Parity', parity, '-Stop', str(int(stopbits))],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                         text=True, encoding='utf-8', bufsize=1)
        self.reader = threading.Thread(target=self._reader, daemon=True)
        self.reader.start()
        try:
            event = self.queue.get(timeout=15)
            if not isinstance(event, dict) or event.get('event') != 'opened':
                raise OSError(event.get('error', 'Не удалось открыть порт Windows.') if isinstance(event, dict) else 'Нет ответа Windows.')
            self.is_open = True
        except (queue.Empty, OSError) as exc:
            self.close()
            detail = str(exc) or 'Windows не ответила за 15 секунд.'
            raise OSError(f'Не удалось открыть {port}: {detail} Закройте другую программу, если она занимает порт.') from exc

    def _reader(self):
        try:
            for line in self.process.stdout:
                try:
                    event = json.loads(line.lstrip('\ufeff'))
                except ValueError:
                    continue
                self.queue.put(base64.b64decode(event['data']) if 'data' in event else event)
        finally:
            self.queue.put({'error': 'Связь с COM-портом Windows завершена.'})

    @property
    def in_waiting(self):
        return len(self.buffer) or (1 if not self.queue.empty() else 0)

    def read(self, size=1):
        if not self.buffer:
            try:
                data = self.queue.get(timeout=.2)
            except queue.Empty:
                return b''
            if isinstance(data, dict):
                raise OSError(data.get('error', 'Ошибка COM-порта Windows.'))
            self.buffer.extend(data)
        data = bytes(self.buffer[:size]); del self.buffer[:size]
        return data

    def close(self):
        self.is_open = False
        if self.process.poll() is None:
            try:
                self.process.stdin.write('stop\n'); self.process.stdin.flush()
                self.process.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                self.process.terminate()
        for stream in (self.process.stdin, self.process.stdout, self.process.stderr):
            try:
                stream.close()
            except OSError:
                pass


def open_port(port, **settings):
    port = port.strip()
    if re.fullmatch(r'COM\d+', port, re.IGNORECASE) and sys.platform != 'win32':
        if not windows_bridge_available():
            raise OSError(f'{port} — порт Windows. В Linux его нужно открывать через мост Windows; powershell.exe или wslpath не найдены. Для Linux-приёмника выберите /dev/ttyUSB… или /dev/ttyACM….')
        return WindowsSerial(port.upper(), **settings)
    import serial
    return serial.Serial(port, **settings)


def open_output(port, role=None, **settings):
    """Open an emulator output. A virtual null-modem pair supplies its peer to the tested app."""
    import serial
    if sys.platform != 'win32' and re.fullmatch(r'COM\d+', port, re.IGNORECASE):
        raise OSError('Выход в Windows COM доступен в установленном приложении. Для теста из WSL используйте /dev/tty…')
    value=serial.Serial(port.strip(),write_timeout=1,**settings)
    value.role=role
    return value
