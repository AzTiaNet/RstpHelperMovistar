#!/usr/local/bin/python3
"""Devuelve en JSON las sesiones RTSP activas (para la API/UI)."""
import json
import os

STATE_FILE = '/var/run/rtsphelper.json'

try:
    with open(STATE_FILE) as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError
    try:
        os.kill(int(data.get('pid', 0)), 0)
    except (OSError, ValueError):
        data = {'sessions': []}
except (OSError, ValueError):
    data = {'sessions': []}

print(json.dumps(data))
