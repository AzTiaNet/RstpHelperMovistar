#!/usr/local/bin/python3
"""Imprime en JSON las aperturas activas.

PENDIENTE: el demonio aún no vuelca su estado; mientras tanto devuelve [].
Formato esperado de /var/run/rtsphelper/sessions.json:
[{"server_ip": "...", "deco_ip": "...", "port": 1234, "remaining": 42}]
"""
import json
import sys

PATH = "/var/run/rtsphelper/sessions.json"

try:
    with open(PATH) as handle:
        data = json.load(handle)
except (OSError, ValueError):
    data = []
json.dump(data, sys.stdout)
