import { useAlerts } from '../../hooks/useBuilding'
import { AlertTicker } from '../shared/AlertTicker'
import { BuildingCrossSection } from './BuildingCrossSection'
import { BuildingRightPanel } from './BuildingRightPanel'

export function BuildingView() {
  const alerts = useAlerts()

  return (
    <>
      <div className="flex flex-1 flex-col overflow-hidden">
        <div className="flex-1 overflow-hidden">
          <BuildingCrossSection />
        </div>
        <AlertTicker messages={alerts?.building ?? []} />
      </div>
      <BuildingRightPanel />
    </>
  )
}
