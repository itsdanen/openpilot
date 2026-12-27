#!/usr/bin/env python3
import openpilot.cereal.messaging as messaging
from opendbc.car.structs import car
from openpilot.common.gps import get_gps_location_service
from openpilot.common.params import Params
from openpilot.common.realtime import config_realtime_process
from openpilot.selfdrive.monitoring.dashcam import is_dashcam, gps_speed
from openpilot.selfdrive.monitoring.policy import DriverMonitoring

DM_SERVICES = ['driverStateV2', 'extrinsicsCalibration', 'carState', 'selfdriveState', 'modelV2']


def read_dashcam(params) -> bool:
  # CarParams is cleared on each onroad transition and written once card fingerprints,
  # so read it without blocking and check again later
  cp_bytes = params.get("CarParams")
  return cp_bytes is not None and is_dashcam(messaging.log_from_bytes(cp_bytes, car.CarParams))


def dmonitoringd_thread():
  config_realtime_process([0, 1, 2, 3], 5)

  params = Params()
  pm = messaging.PubMaster(['driverMonitoringState'])
  gps_service = get_gps_location_service(params)
  # GPS is only used in dashcam mode, so it never gates the normal checks
  sm = messaging.SubMaster(DM_SERVICES + [gps_service], poll='driverStateV2',
                           ignore_alive=[gps_service], ignore_avg_freq=[gps_service], ignore_valid=[gps_service])

  DM = DriverMonitoring(rhd_saved=params.get_bool("IsRhdDetected"), always_on=params.get_bool("AlwaysOnDM"))
  demo_mode=False
  dashcam = read_dashcam(params)

  # 20Hz <- dmonitoringmodeld
  while True:
    sm.update()
    if not sm.updated['driverStateV2']:
      # iterate when model has new output
      continue

    valid = sm.all_checks(DM_SERVICES)
    if demo_mode and sm.valid['driverStateV2']:
      DM.run_step(sm, demo=True)
    elif valid:
      DM.run_step(sm, demo=demo_mode, dashcam=dashcam, gps_speed=gps_speed(sm, gps_service) if dashcam else None)

    # publish
    dat = DM.get_state_packet(valid=valid)
    pm.send('driverMonitoringState', dat)

    # load live always-on toggle
    if sm['driverStateV2'].frameId % 40 == 1:
      DM.always_on = params.get_bool("AlwaysOnDM")
      demo_mode = params.get_bool("IsDriverViewEnabled")
      dashcam = read_dashcam(params)

    # save rhd virtual toggle every 5 mins
    if (sm['driverStateV2'].frameId % 6000 == 0 and not demo_mode and
     DM.wheelpos_offsetter.filtered_stat.n > DM.settings._WHEELPOS_FILTER_MIN_COUNT and
     DM.wheel_on_right == (DM.wheelpos_offsetter.filtered_stat.M > DM.settings._WHEELPOS_THRESHOLD)):
      params.put_bool("IsRhdDetected", DM.wheel_on_right)

def main():
  dmonitoringd_thread()


if __name__ == '__main__':
  main()
