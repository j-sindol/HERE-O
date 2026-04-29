import { buildingHandlers } from './buildings'
import { floorPlanHandlers } from './floorPlans'
import { deviceHandlers } from './devices'
import { baselineHandlers } from './baseline'
import { incidentHandlers } from './incidents'

export const handlers = [
  ...buildingHandlers,
  ...floorPlanHandlers,
  ...deviceHandlers,
  ...baselineHandlers,
  ...incidentHandlers,
]
