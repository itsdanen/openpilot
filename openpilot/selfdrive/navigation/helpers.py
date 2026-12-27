import time


def latest_gps_source(sm) -> str | None:
  """The service with the freshest usable GPS fix, or None."""
  now = time.monotonic()
  sources = [s for s in ('gpsLocation', 'gpsLocationExternal')
             if sm.valid[s] and sm[s].hasFix and 0 <= now - sm.recv_time[s] < 2]
  return max(sources, key=lambda s: sm.logMonoTime[s]) if sources else None


def format_distance(meters: float, metric: bool) -> str:
  """m / ft under 1000 m / 300 m, km / mi beyond."""
  meters = max(meters, 0.)
  if metric:
    return f'{round(meters / 10) * 10} m' if meters < 1000 else f'{meters / 1000:.1f} km'
  return f'{round(meters * 3.28084 / 50) * 50} ft' if meters < 300 else f'{meters / 1609.344:.1f} mi'


def format_remaining(seconds: float, meters: float, metric: bool) -> str:
  """Time and distance left on the route, such as '12 min • 5.4 mi'. The bullet is one of the few non-ASCII glyphs in the UI font."""
  minutes = max(1, round(max(seconds, 0.) / 60))
  time_text = f'{minutes} min' if minutes < 60 else f'{minutes // 60} h {minutes % 60} min'
  return f'{time_text} • {format_distance(meters, metric)}'
