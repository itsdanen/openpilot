"""Driver monitoring inputs for dashcam mode.

An unrecognized car runs the mock car interface, so carState is empty: vEgo is 0
and the gear is unknown. Driver monitoring needs both, otherwise it resets
awareness every step and never alerts. In dashcam mode speed comes from GPS
instead, and a fresh fix stands in for "in drive". No fix pauses monitoring.
"""
import time

GPS_MAX_AGE = 2.0  # s, qcomgpsd publishes at 1 Hz


def is_dashcam(cp) -> bool:
  """True for a car openpilot only records on (unrecognized or dashcam-only)."""
  return cp is not None and cp.passive and not cp.notCar


def gps_speed(sm, service: str, now: float | None = None) -> float | None:
  """Speed in m/s from a fresh GPS fix, or None when there is no usable fix."""
  if not sm.seen[service] or not sm.valid[service]:
    return None
  msg = sm[service]
  if not msg.hasFix:
    return None
  now = time.monotonic() if now is None else now
  if not 0 <= now - sm.recv_time[service] < GPS_MAX_AGE:
    return None
  return max(float(msg.speed), 0.)
