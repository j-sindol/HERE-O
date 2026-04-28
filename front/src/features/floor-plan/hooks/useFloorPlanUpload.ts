import { useState } from 'react'
import { issuePresignedUrl } from '../api/issuePresignedUrl'
import { uploadToS3 } from '../api/uploadToS3'
import { commitFloorPlan } from '../api/commitFloorPlan'
import type { CommitFloorPlanResponse, FloorPlanCategory } from '@/types/floorPlan'

export type UploadStep = 'idle' | 'presigning' | 'uploading' | 'committing' | 'done' | 'error'

type Params = {
  buildingId: number
  category: FloorPlanCategory
  typeCode: string
}

type Result = {
  step: UploadStep
  progress: number
  upload: (file: File) => Promise<CommitFloorPlanResponse | null>
  reset: () => void
}

export function useFloorPlanUpload({ buildingId, category, typeCode }: Params): Result {
  const [step, setStep] = useState<UploadStep>('idle')
  const [progress, setProgress] = useState(0)

  async function upload(file: File): Promise<CommitFloorPlanResponse | null> {
    try {
      setStep('presigning')
      setProgress(5)

      const presigned = await issuePresignedUrl({
        buildingId,
        category,
        typeCode,
        fileName: file.name,
        contentType: file.type || 'image/png',
      })

      setStep('uploading')
      setProgress(20)

      await uploadToS3(presigned.presignedUrl, file, (pct) => {
        setProgress(20 + Math.round(pct * 0.6)) // 20–80%
      })

      setStep('committing')
      setProgress(85)

      // The public object URL (without query params) is used as the imageUrl for the commit
      const imageUrl = presigned.presignedUrl.split('?')[0]
      const result = await commitFloorPlan(presigned.floorPlanId, imageUrl)

      setStep('done')
      setProgress(100)
      return result
    } catch {
      setStep('error')
      return null
    }
  }

  function reset() {
    setStep('idle')
    setProgress(0)
  }

  return { step, progress, upload, reset }
}
