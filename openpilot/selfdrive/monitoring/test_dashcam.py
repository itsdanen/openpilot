from types import SimpleNamespace

from opendbc.car.structs import car
from openpilot.cereal import log
from openpilot.common.realtime import DT_DMON
from openpilot.common.test import OpenpilotTestCase
from openpilot.selfdrive.monitoring.dashcam import GPS_MAX_AGE, gps_speed, is_dashcam
from openpilot.selfdrive.monitoring.policy import DriverMonitoring
from openpilot.selfdrive.monitoring.test_monitoring import msg_ATTENTIVE, msg_DISTRACTED

AlertLevel = log.DriverMonitoringState.AlertLevel
GPS = 'gpsLocation'
NOW = 1000.
HIGHWAY = 25.  # m/s


class FakeSM(dict):
  """The parts of SubMaster that dmonitoringd and policy read."""
  def __init__(self, gps=None, seen=True, valid=True, age=0.5):
    model = log.ModelDataV2.new_message()
    model.meta.disengagePredictions.brakeDisengageProbs = [0.]
    cal = log.ExtrinsicsCalibration.new_message()
    cal.rpyCalib = [0., 0., 0.]
    super().__init__({
      'modelV2': model,
      'extrinsicsCalibration': cal,
      'carState': car.CarState(),  # the mock interface publishes an empty CarState
      'selfdriveState': log.SelfdriveState.new_message(),
      GPS: gps,
    })
    self.seen = {GPS: seen}
    self.valid = {GPS: valid}
    self.recv_time = {GPS: NOW - age}


def fix(speed, has_fix=True):
  return SimpleNamespace(speed=speed, hasFix=has_fix)


class TestGpsSpeed(OpenpilotTestCase):
  def test_fresh_fix(self):
    assert gps_speed(FakeSM(fix(HIGHWAY)), GPS, now=NOW) == HIGHWAY

  def test_no_fix(self):
    assert gps_speed(FakeSM(fix(HIGHWAY, has_fix=False)), GPS, now=NOW) is None

  def test_stale_fix(self):
    assert gps_speed(FakeSM(fix(HIGHWAY), age=GPS_MAX_AGE + 0.1), GPS, now=NOW) is None

  def test_never_seen(self):
    assert gps_speed(FakeSM(fix(HIGHWAY), seen=False), GPS, now=NOW) is None

  def test_invalid(self):
    assert gps_speed(FakeSM(fix(HIGHWAY), valid=False), GPS, now=NOW) is None

  def test_negative_speed_clamped(self):
    assert gps_speed(FakeSM(fix(-0.3)), GPS, now=NOW) == 0.


class TestIsDashcam(OpenpilotTestCase):
  def test_cases(self):
    assert is_dashcam(SimpleNamespace(passive=True, notCar=False))
    assert not is_dashcam(SimpleNamespace(passive=False, notCar=False))
    assert not is_dashcam(SimpleNamespace(passive=True, notCar=True))
    assert not is_dashcam(None)


class TestDashcamMonitoring(OpenpilotTestCase):
  def _run(self, ds_msgs, speed, dashcam=True, always_on=True):
    DM = DriverMonitoring(always_on=always_on)
    levels = []
    for ds in ds_msgs:
      sm = FakeSM()
      sm['driverStateV2'] = ds
      DM.run_step(sm, dashcam=dashcam, gps_speed=speed)
      levels.append(DM.alert_level)
    return levels

  def _distracted(self, seconds=None):
    seconds = seconds or DriverMonitoring().settings._VISION_POLICY_ALERT_3_TIMEOUT + 5
    return [msg_DISTRACTED] * int(seconds / DT_DMON)

  def test_distracted_at_speed_alerts(self):
    levels = self._run(self._distracted(), HIGHWAY)
    assert AlertLevel.one in levels
    assert AlertLevel.two in levels
    # always-on DM while not engaged holds at orange, never the red "disengage" alert
    assert AlertLevel.three not in levels

  def test_attentive_no_alert(self):
    seconds = DriverMonitoring().settings._VISION_POLICY_ALERT_3_TIMEOUT + 5
    levels = self._run([msg_ATTENTIVE] * int(seconds / DT_DMON), HIGHWAY)
    assert set(levels) == {AlertLevel.none}

  def test_no_gps_fix_pauses(self):
    assert set(self._run(self._distracted(), None)) == {AlertLevel.none}

  def test_parked_no_alert(self):
    assert set(self._run(self._distracted(), 0.)) == {AlertLevel.none}

  def test_always_on_off_no_alert(self):
    assert set(self._run(self._distracted(), HIGHWAY, always_on=False)) == {AlertLevel.none}

  def test_stock_path_never_alerts(self):
    # without the dashcam inputs the empty CarState (vEgo 0, gear unknown) resets awareness every step
    assert set(self._run(self._distracted(), HIGHWAY, dashcam=False)) == {AlertLevel.none}

  def test_recovers_when_attentive(self):
    s = DriverMonitoring().settings
    msgs = self._distracted(s._VISION_POLICY_ALERT_2_TIMEOUT + 1) + [msg_ATTENTIVE] * int(10 / DT_DMON)
    levels = self._run(msgs, HIGHWAY)
    assert AlertLevel.two in levels
    assert levels[-1] == AlertLevel.none
