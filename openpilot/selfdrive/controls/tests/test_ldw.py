from types import SimpleNamespace

from openpilot.cereal import log
from openpilot.common.realtime import DT_MDL
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.controls.lib.ldw import LDW_MIN_SPEED, LaneDepartureWarning

FAST = LDW_MIN_SPEED + 5.
SLOW = LDW_MIN_SPEED - 5.
AFTER_BLINKER_COOLDOWN = int(6. / DT_MDL)


def model(drift_left=False, drift_right=False):
  """Model output with both lane lines seen. A drift puts that line close and predicts crossing it."""
  desire = [0.] * 8
  desire[log.Desire.laneChangeLeft] = 0.9 if drift_left else 0.
  desire[log.Desire.laneChangeRight] = 0.9 if drift_right else 0.
  y = [-5.4, -0.5 if drift_left else -1.8, 0.5 if drift_right else 1.8, 5.4]
  return SimpleNamespace(meta=SimpleNamespace(desirePrediction=desire),
                         laneLineProbs=[0.9] * 4,
                         laneLines=[SimpleNamespace(y=[v]) for v in y])


def car_state(v_ego=0., blinker=False):
  return SimpleNamespace(vEgo=v_ego, leftBlinker=blinker, rightBlinker=False)


CC = SimpleNamespace(latActive=False)


class TestLaneDepartureWarning(OpenpilotTestCase):
  def _update(self, **kwargs):
    ldw = LaneDepartureWarning()
    ldw.update(AFTER_BLINKER_COOLDOWN, kwargs.pop('modelV2', model(drift_left=True)), kwargs.pop('CS', car_state(FAST)), CC, **kwargs)
    return ldw

  def test_car_speed(self):
    ldw = self._update()
    assert ldw.left and not ldw.right

  def test_right(self):
    ldw = self._update(modelV2=model(drift_right=True))
    assert ldw.right and not ldw.left

  def test_no_drift(self):
    assert not self._update(modelV2=model()).warning

  def test_car_too_slow(self):
    assert not self._update(CS=car_state(SLOW)).warning

  def test_blinker_suppresses(self):
    assert not self._update(CS=car_state(FAST, blinker=True)).warning

  # dashcam mode: the mock car reports vEgo 0, speed comes from GPS
  def test_dashcam_gps_speed(self):
    assert self._update(CS=car_state(0.), v_ego=FAST).left

  def test_dashcam_gps_too_slow(self):
    assert not self._update(CS=car_state(0.), v_ego=SLOW).warning

  def test_dashcam_no_gps_fix(self):
    # plannerd passes 0 when there is no fix
    assert not self._update(CS=car_state(0.), v_ego=0.).warning

  def test_stock_dashcam_never_warns(self):
    assert not self._update(CS=car_state(0.)).warning
