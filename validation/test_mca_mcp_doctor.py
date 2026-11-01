"""Regression tests for diagnostic claims and false-success detection."""
import base64
import tempfile
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

from mca_mcp_doctor import classify, discovery_check, summarize_result, stack_snapshot


class DoctorTests(unittest.TestCase):
    def test_missing_discovery_is_not_inferred_as_maya_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            result = discovery_check(Path(folder) / 'absent.json', .1)
        self.assertEqual(result['cause'], 'DISCOVERY_MISSING')

    def test_invalid_port_does_not_attempt_connection(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'api.json'
            path.write_text('{"port": true}', encoding='utf-8')
            self.assertEqual(discovery_check(path, .1)['cause'], 'DISCOVERY_INVALID')

    def test_success_flag_cannot_hide_invalid_capture(self):
        result = NS(isError=False, content=[NS(type='image', mimeType='image/png',
                                             data=base64.b64encode(b'bad').decode())])
        with self.assertRaises(ValueError):
            summarize_result(result, 'capture_maya_viewport')

    def test_error_shaped_content_is_failure(self):
        result = NS(isError=True, content=[NS(type='text', text='no discovery file at X')])
        self.assertEqual(summarize_result(result, 'read_mca_output')['status'], 'FAIL')

    def test_capture_timeout_distinguished_from_connect_failure(self):
        self.assertEqual(classify('Timed out waiting for capture result'), 'DCC_RESULT_TIMEOUT')
        self.assertEqual(classify('Could not connect to MCA Editor'), 'API_CONNECT_FAILED')

    def test_live_stack_identifies_approval_wait(self):
        response = NS(returncode=0, stdout='MainThread\npostSecurityWarning (CommandPort.py:61)', stderr='')
        with patch('mca_mcp_doctor.subprocess.run', return_value=response):
            result = stack_snapshot(Path('py-spy.exe'), [123])
        self.assertEqual(result['cause'], 'COMMAND_PORT_APPROVAL_PENDING')

    def test_stack_access_failure_does_not_claim_maya_healthy(self):
        response = NS(returncode=1, stdout='', stderr='Access denied')
        with patch('mca_mcp_doctor.subprocess.run', return_value=response):
            result = stack_snapshot(Path('py-spy.exe'), [123])
        self.assertEqual(result['status'], 'UNTESTED')


if __name__ == '__main__':
    unittest.main()
