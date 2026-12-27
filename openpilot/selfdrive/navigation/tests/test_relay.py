import json

from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.navigation.helpers import format_distance, format_remaining
from openpilot.selfdrive.navigation.relay import MAX_DATAGRAM, MAX_DISTANCE, MAX_TEXT, STALE_SECONDS, \
                                                 build_message, fresh, parse_datagram

GOOD = {"v": 1, "text": "Main St", "secondary": "toward I-5", "distance": 320.0, "type": "turn",
        "modifier": "left", "remaining_m": 5400.0, "remaining_s": 620.0}


def datagram(**changes) -> bytes:
  msg = {**GOOD, **changes}
  return json.dumps({k: v for k, v in msg.items() if v is not ...}).encode()


class TestParseDatagram(OpenpilotTestCase):
  def test_good(self):
    assert parse_datagram(datagram()) == {k: v for k, v in GOOD.items() if k != 'v'}

  def test_rejects_garbage(self):
    for data in (b'', b'not json', b'\xff\xfe', b'[1, 2]', b'"text"', b'null'):
      assert parse_datagram(data) is None, data

  def test_rejects_wrong_version(self):
    assert parse_datagram(datagram(v=2)) is None
    assert parse_datagram(datagram(v=...)) is None

  def test_rejects_oversize(self):
    assert parse_datagram(datagram(secondary='x' * MAX_DATAGRAM)) is None

  def test_rejects_bad_distance(self):
    for distance in (..., None, "320", True, [320]):
      assert parse_datagram(datagram(distance=distance)) is None, distance
    assert parse_datagram(json.dumps({**GOOD, 'distance': float('nan')}).encode()) is None
    assert parse_datagram(json.dumps({**GOOD, 'distance': float('inf')}).encode()) is None

  def test_clamps_numbers(self):
    parsed = parse_datagram(datagram(distance=-5, remaining_m=1e12, remaining_s=-1))
    assert parsed['distance'] == 0.
    assert parsed['remaining_m'] == MAX_DISTANCE
    assert parsed['remaining_s'] == 0.

  def test_optional_fields_default(self):
    parsed = parse_datagram(json.dumps({"v": 1, "distance": 100}).encode())
    assert parsed == {'text': '', 'secondary': '', 'distance': 100., 'type': '', 'modifier': '',
                      'remaining_m': 0., 'remaining_s': 0.}

  def test_cleans_text(self):
    parsed = parse_datagram(datagram(text='  Main\n\x00St\t ', secondary=123))
    assert parsed['text'] == 'MainSt'
    assert parsed['secondary'] == ''
    assert len(parse_datagram(datagram(text='x' * 200))['text']) == MAX_TEXT

  def test_unknown_maneuver_dropped(self):
    parsed = parse_datagram(datagram(type='teleport', modifier='up'))
    assert parsed['type'] == '' and parsed['modifier'] == ''
    parsed = parse_datagram(datagram(type=['turn'], modifier={'a': 1}))
    assert parsed['type'] == '' and parsed['modifier'] == ''


class TestBuildMessage(OpenpilotTestCase):
  def test_instruction(self):
    msg = build_message(parse_datagram(datagram()))
    nav = msg.navInstruction
    assert msg.valid
    assert nav.maneuverPrimaryText == 'Main St'
    assert nav.maneuverSecondaryText == 'toward I-5'
    assert nav.maneuverDistance == 320.
    assert (nav.maneuverType, nav.maneuverModifier) == ('turn', 'left')
    assert nav.distanceRemaining == 5400.
    assert nav.timeRemaining == 620.

  def test_none_is_invalid(self):
    msg = build_message(None)
    assert not msg.valid
    assert msg.which() == 'navInstruction'

  def test_fresh(self):
    assert not fresh(None, 100.)
    assert fresh(100., 100.)
    assert fresh(100., 100. + STALE_SECONDS - 0.1)
    assert not fresh(100., 100. + STALE_SECONDS)


class TestFormat(OpenpilotTestCase):
  def test_distance_imperial(self):
    assert format_distance(30, False) == '100 ft'
    assert format_distance(150, False) == '500 ft'
    assert format_distance(1609.344, False) == '1.0 mi'
    assert format_distance(-5, False) == '0 ft'

  def test_distance_metric(self):
    assert format_distance(154, True) == '150 m'
    assert format_distance(2500, True) == '2.5 km'

  def test_remaining(self):
    assert format_remaining(620, 5400, False) == '10 min • 3.4 mi'
    assert format_remaining(0, 0, False) == '1 min • 0 ft'
    assert format_remaining(2 * 3600 + 5 * 60, 160934.4, False) == '2 h 5 min • 100.0 mi'
