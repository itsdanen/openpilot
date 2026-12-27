#!/usr/bin/env python3
"""Show turn instructions from a phone app.

The phone does the routing and sends the current instruction as one JSON datagram a
second over the local network (the phone's hotspot). This publishes it as
navInstruction for the onroad UI. It only feeds a display, nothing here reaches the car.

Datagram, UTF-8 JSON object:
  {"v": 1, "text": "Main St", "secondary": "", "distance": 320.0, "type": "turn",
   "modifier": "left", "remaining_m": 5400.0, "remaining_s": 620.0}
distance and remaining_m are meters, remaining_s is seconds.
"""
import json
import math
import select
import socket
import time

import openpilot.cereal.messaging as messaging

PORT = 8228
VERSION = 1
MAX_DATAGRAM = 1024
MAX_TEXT = 64
STALE_SECONDS = 5.  # no datagram for this long clears the banner
MAX_DISTANCE = 2e7  # m, half the Earth's circumference
MAX_TIME = 7 * 86400.  # s

# Mapbox's names, which the UI already draws
MODIFIERS = ('uturn', 'sharp left', 'left', 'slight left', 'straight', 'slight right', 'right', 'sharp right')
TYPES = ('turn', 'depart', 'arrive', 'merge', 'on ramp', 'off ramp', 'fork', 'roundabout', 'continue', 'new name', 'end of road')


def _text(value) -> str:
  if not isinstance(value, str):
    return ''
  return ''.join(c for c in value if c.isprintable()).strip()[:MAX_TEXT]


def _number(value, maximum: float) -> float | None:
  # bool is an int in Python, and JSON allows neither NaN nor infinity
  if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
    return None
  return min(max(float(value), 0.), maximum)


def parse_datagram(data: bytes) -> dict | None:
  """The instruction in one datagram, or None when it is not a usable one."""
  if len(data) > MAX_DATAGRAM:
    return None
  try:
    msg = json.loads(data.decode('utf-8'))
  except (UnicodeDecodeError, ValueError):
    return None
  if not isinstance(msg, dict) or msg.get('v') != VERSION:
    return None

  distance = _number(msg.get('distance'), MAX_DISTANCE)
  if distance is None:
    return None
  return {
    'text': _text(msg.get('text')),
    'secondary': _text(msg.get('secondary')),
    'distance': distance,
    'type': msg.get('type') if msg.get('type') in TYPES else '',
    'modifier': msg.get('modifier') if msg.get('modifier') in MODIFIERS else '',
    'remaining_m': _number(msg.get('remaining_m'), MAX_DISTANCE) or 0.,
    'remaining_s': _number(msg.get('remaining_s'), MAX_TIME) or 0.,
  }


def build_message(instruction: dict | None):
  """navInstruction for the UI. Without an instruction it is invalid, which hides the banner."""
  msg = messaging.new_message('navInstruction', valid=instruction is not None)
  if instruction is not None:
    nav = msg.navInstruction
    nav.maneuverPrimaryText = instruction['text']
    nav.maneuverSecondaryText = instruction['secondary']
    nav.maneuverDistance = instruction['distance']
    nav.maneuverType = instruction['type']
    nav.maneuverModifier = instruction['modifier']
    nav.distanceRemaining = instruction['remaining_m']
    nav.timeRemaining = instruction['remaining_s']
  return msg


def fresh(received_t: float | None, now: float) -> bool:
  return received_t is not None and 0 <= now - received_t < STALE_SECONDS


def main():
  pm = messaging.PubMaster(['navInstruction'])
  sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
  sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
  sock.bind(('0.0.0.0', PORT))

  instruction, received_t = None, None
  next_publish = time.monotonic()
  while True:
    # take datagrams as they come, publish at 1 Hz
    ready, _, _ = select.select([sock], [], [], max(next_publish - time.monotonic(), 0.))
    if ready:
      parsed = parse_datagram(sock.recvfrom(MAX_DATAGRAM + 1)[0])
      if parsed is not None:
        instruction, received_t = parsed, time.monotonic()

    now = time.monotonic()
    if now >= next_publish:
      pm.send('navInstruction', build_message(instruction if fresh(received_t, now) else None))
      next_publish = max(next_publish + 1., now)


if __name__ == "__main__":
  main()
