import itertools
import raylib_nb as rl
from openpilot.selfdrive.navigation.helpers import format_distance, format_remaining
from openpilot.selfdrive.ui.ui_state import ui_state
from openpilot.system.ui.lib.application import gui_app, FontWeight
from openpilot.system.ui.lib.text_measure import measure_text_cached
from openpilot.system.ui.widgets import Widget

WIDTH = 660
HEIGHT = 204  # the set speed box's height, which sits at the other end of the header
MARGIN_X = 60
MARGIN_Y = 45
ICON_WIDTH = 170
TEXT_PAD = 24
ARROW_SCALE = 5
ARROW_THICKNESS = 18

DISTANCE_SIZE = 84
STREET_SIZE = 46
REMAINING_SIZE = 34

BACKGROUND = rl.Color(0, 0, 0, 166)
BORDER = rl.Color(255, 255, 255, 75)
ACCENT = rl.Color(155, 230, 185, 255)
MUTED = rl.Color(200, 200, 200, 255)

# arrows on a small grid around their center, drawn as one thick line
STRAIGHT = [(0, 14), (0, -12), (-6, -5), (0, -12), (6, -5)]
TURN_RIGHT = [(-9, 14), (-9, -4), (-2, -9), (9, -9), (3, -15), (9, -9), (3, -3)]


def arrow_shape(maneuver_type: str, modifier: str) -> list[tuple[float, float]] | None:
  """Points of the arrow for a maneuver, or None for arriving, which is drawn as a dot."""
  if maneuver_type == 'arrive':
    return None
  if modifier in ('straight', ''):
    return STRAIGHT
  flip = -1 if 'left' in modifier or modifier == 'uturn' else 1
  return [(flip * x, y) for x, y in TURN_RIGHT]


def fit_text(font, text: str, size: int, max_width: float) -> str:
  """The text, cut with dots when it is wider than max_width. The UI font has no ellipsis glyph."""
  if measure_text_cached(font, text, size).x <= max_width:
    return text
  while text and measure_text_cached(font, text + '...', size).x > max_width:
    text = text[:-1]
  return text.rstrip() + '...'


class NavBanner(Widget):
  """The next turn from the phone relay or navd: arrow, distance, street and what is left of the route."""

  def __init__(self):
    super().__init__()
    self._font_bold: rl.Font = gui_app.font(FontWeight.BOLD)
    self._font_semi_bold: rl.Font = gui_app.font(FontWeight.SEMI_BOLD)
    self._font_medium: rl.Font = gui_app.font(FontWeight.MEDIUM)

  def _render(self, rect: rl.Rectangle) -> None:
    sm = ui_state.sm
    if not (sm.valid['navInstruction'] and sm.alive['navInstruction']):
      return
    instruction = sm['navInstruction']

    x = rect.x + rect.width - WIDTH - MARGIN_X
    y = rect.y + MARGIN_Y
    box = rl.Rectangle(x, y, WIDTH, HEIGHT)
    rl.draw_rectangle_rounded(box, 0.35, 10, BACKGROUND)
    rl.draw_rectangle_rounded_lines_ex(box, 0.35, 10, 6, BORDER)

    center = (x + ICON_WIDTH / 2 + 8, y + HEIGHT / 2)
    shape = arrow_shape(instruction.maneuverType, instruction.maneuverModifier)
    if shape is None:
      rl.draw_circle_v(rl.Vector2(*center), 34, ACCENT)
    else:
      points = [rl.Vector2(center[0] + ARROW_SCALE * px, center[1] + ARROW_SCALE * py) for px, py in shape]
      for a, b in itertools.pairwise(points):
        rl.draw_line_ex(a, b, ARROW_THICKNESS, ACCENT)
      for point in points:  # round the joins of the thick line
        rl.draw_circle_v(point, ARROW_THICKNESS / 2, ACCENT)

    text_x = x + ICON_WIDTH + TEXT_PAD
    text_width = WIDTH - ICON_WIDTH - 2 * TEXT_PAD
    distance = format_distance(instruction.maneuverDistance, ui_state.is_metric)
    rl.draw_text_ex(self._font_bold, distance, rl.Vector2(text_x, y + 14), DISTANCE_SIZE, 0, rl.WHITE)

    street = fit_text(self._font_semi_bold, instruction.maneuverPrimaryText, STREET_SIZE, text_width)
    rl.draw_text_ex(self._font_semi_bold, street, rl.Vector2(text_x, y + 102), STREET_SIZE, 0, rl.WHITE)

    remaining = format_remaining(instruction.timeRemaining, instruction.distanceRemaining, ui_state.is_metric)
    rl.draw_text_ex(self._font_medium, remaining, rl.Vector2(text_x, y + 156), REMAINING_SIZE, 0, MUTED)
