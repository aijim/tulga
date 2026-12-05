"""Run the selected fixture suite with network sockets disabled."""
import os
import socket
import sys
import unittest

for key in ('OPENAI_API_KEY', 'RUN_MODEL_TESTS'):
    os.environ.pop(key, None)

def blocked(*args, **kwargs):
    raise RuntimeError('network disabled for offline evaluation')

socket.socket.connect = blocked
socket.socket.connect_ex = blocked
names = [
    'tests.test_download_effect_recovery', 'tests.test_procedural_context',
    'tests.test_workbook_modification', 'tests.test_flat_reactive',
    'tests.test_tau2_reference_reactive', 'tests.test_exact_arithmetic',
    'tests.test_workplace_skill_collection', 'tests.test_events',
    'tests.test_pdf_edit', 'tests.test_table_processing',
    'tests.test_artifact_bindings', 'tests.test_execution_binding',
    'tests.test_lossless_context_dedup', 'tests.test_workplace_regression_driver',
]
result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.loadTestsFromNames(names))
sys.exit(0 if result.wasSuccessful() else 1)
