"""Regression checks using a live SRCN V5 capture; no HA runtime required."""
import importlib
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'custom_components' / 'kkl_ble'
# Load the standalone protocol modules without running HA's integration setup.
for name, path in [('_kkl_regression', ROOT), ('_kkl_regression.protocol', ROOT / 'protocol')]:
    module = types.ModuleType(name)
    module.__path__ = [str(path)]
    sys.modules[name] = module
framing = importlib.import_module('_kkl_regression.protocol.framing')
commands = importlib.import_module('_kkl_regression.protocol.commands')

MAC = '26:04:18:00:F4:6F'
CHUNKS = [
    bytes.fromhex('4948a5853124393939393d393939783a61300438'),
    bytes.fromhex('956d30fd3939390b3939393b39393c2bc758'),
]

class SrcnCaptureTests(unittest.TestCase):
    def test_verified_read_query(self):
        self.assertEqual(
            framing.create_long_frame(MAC, bytes.fromhex('65 6d 65'), mode=1).hex(),
            '4948a5a6c0c8c0fa9a',
        )

    def test_fragmented_v5_capture(self):
        parser = framing.FrameReassembler(MAC)
        self.assertIsNone(parser.push_chunk(CHUNKS[0]))
        payload = parser.push_chunk(CHUNKS[1])
        self.assertIsNotNone(payload)
        plain = bytes(b ^ 0x9C for b in payload)
        self.assertEqual(plain[:2], bytes.fromhex('08 1d'))
        self.assertEqual(sum(plain[:-1]) & 255, plain[-1])
        reading = commands.parse_socket_data_payload(payload)
        self.assertEqual(reading.voltage, 236.5)
        self.assertEqual(reading.current, 0.428)
        self.assertEqual(reading.power, 85.6)
        self.assertEqual(reading.power_factor, 0.84)
        self.assertEqual(reading.energy, 0.04)
        self.assertEqual(reading.duration, 65 * 60)

    def test_duplicate_notifications_and_next_poll_recover(self):
        parser = framing.FrameReassembler(MAC)
        replies = []
        for chunk in CHUNKS + CHUNKS:
            for _ in range(2):
                payload = parser.push_chunk(chunk)
                if payload is not None:
                    replies.append(payload)
        self.assertEqual(len(replies), 2)
        for payload in replies:
            self.assertEqual(commands.parse_socket_data_payload(payload).power, 85.6)

    def test_header_can_span_notifications(self):
        parser = framing.FrameReassembler(MAC)
        replies = []
        for byte in b"".join(CHUNKS):
            payload = parser.push_chunk(bytes([byte]))
            if payload is not None:
                replies.append(payload)
        self.assertEqual(len(replies), 1)
        self.assertEqual(commands.parse_socket_data_payload(replies[0]).voltage, 236.5)

    def test_corrupt_frame_then_valid_frame_recovers(self):
        parser = framing.FrameReassembler(MAC)
        bad = bytearray(b"".join(CHUNKS))
        bad[-1] ^= 1
        self.assertIsNone(parser.push_chunk(bad))
        payload = parser.push_chunk(b"".join(CHUNKS))
        self.assertIsNotNone(payload)
        self.assertEqual(commands.parse_socket_data_payload(payload).current, 0.428)

    def test_corrupt_crc_is_rejected(self):
        wire = bytearray(b''.join(CHUNKS))
        wire[-1] ^= 1
        self.assertIsNone(framing.FrameReassembler(MAC).push_chunk(wire))

if __name__ == '__main__':
    unittest.main()
