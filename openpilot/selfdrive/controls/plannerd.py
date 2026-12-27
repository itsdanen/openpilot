#!/usr/bin/env python3
from opendbc.car.structs import car
from openpilot.common.params import Params
from openpilot.common.realtime import Priority, config_realtime_process
from openpilot.common.swaglog import cloudlog
from openpilot.selfdrive.controls.lib.ldw import LaneDepartureWarning
from openpilot.selfdrive.controls.lib.longitudinal_planner import LongitudinalPlanner
from openpilot.common.gps import get_gps_location_service
from openpilot.selfdrive.monitoring.dashcam import is_dashcam, gps_speed
import openpilot.cereal.messaging as messaging

PLAN_SERVICES = ['carControl', 'carState', 'controlsState', 'radarState', 'modelV2', 'selfdriveState', 'vehicleParameters']


def main():
  config_realtime_process(6, Priority.CTRL_LOW)

  cloudlog.info("plannerd is waiting for CarParams")
  params = Params()
  CP = messaging.log_from_bytes(params.get("CarParams", block=True), car.CarParams)
  cloudlog.info("plannerd got CarParams: %s", CP.brand)

  ldw = LaneDepartureWarning()
  longitudinal_planner = LongitudinalPlanner(CP)
  pm = messaging.PubMaster(['longitudinalPlan', 'driverAssistance'])
  # an unrecognized car has no speed in carState, so dashcam mode checks lane departure on GPS speed
  dashcam = is_dashcam(CP)
  gps_service = get_gps_location_service(params)
  sm = messaging.SubMaster(PLAN_SERVICES + [gps_service], poll='modelV2',
                           ignore_alive=[gps_service], ignore_avg_freq=[gps_service], ignore_valid=[gps_service])

  while True:
    sm.update()
    if sm.updated['modelV2']:
      longitudinal_planner.update(sm)
      longitudinal_planner.publish(sm, pm)

      ldw.update(sm.frame, sm['modelV2'], sm['carState'], sm['carControl'],
                 v_ego=(gps_speed(sm, gps_service) or 0.) if dashcam else None)
      msg = messaging.new_message('driverAssistance')
      msg.valid = sm.all_checks(PLAN_SERVICES)
      msg.driverAssistance.leftLaneDeparture = ldw.left
      msg.driverAssistance.rightLaneDeparture = ldw.right
      pm.send('driverAssistance', msg)


if __name__ == "__main__":
  main()
