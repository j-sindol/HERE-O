import axios from 'axios'

// S3 presigned URL PUT — bare axios instance (no baseURL, no custom headers)
export async function uploadToS3(
  presignedUrl: string,
  file: File,
  onProgress?: (pct: number) => void,
): Promise<void> {
  await axios.put(presignedUrl, file, {
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
    onUploadProgress: (ev) => {
      if (ev.total && onProgress) onProgress(Math.round((ev.loaded / ev.total) * 100))
    },
  })
}
