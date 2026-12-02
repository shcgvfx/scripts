"""Toolkit logging that is safe both inside and outside Maya."""
import logging

LOGGER_NAME = "maya_rig_toolkit"
logger = logging.getLogger(LOGGER_NAME)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[RigToolkit] %(levelname)s: %(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
