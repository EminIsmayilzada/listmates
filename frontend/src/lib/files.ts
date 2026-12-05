// Image and PDF uploads (issue #3). The backend keeps them in GridFS: POST /files, GET /files/{fileId}.
import { ApiError, api } from '@/lib/api'

export const MAX_FILE_BYTES = 10 * 1024 * 1024 // the backend's limit
export const ALLOWED_FILE_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp', 'application/pdf']

export type UploadedFile = {
  fileId: string
  /** Relative, e.g. /api/v1/files/<id>. Same origin, so the login cookie goes with it. */
  url: string
  contentType: string
  size: number
}

/**
 * Uploads one file and returns where it can be opened. Files that are clearly too big or of the
 * wrong type are refused here, before sending; the server checks again (413 FILE_TOO_LARGE,
 * 400 UNSUPPORTED_FILE_TYPE) and those errors are thrown as ApiError like any other.
 */
export async function uploadFile(file: File): Promise<UploadedFile> {
  if (file.size > MAX_FILE_BYTES) {
    throw new ApiError('FILE_TOO_LARGE', `"${file.name}" is too big. Files can be at most 10 MB.`, 413)
  }
  // An empty type means the browser didn't know; let the server look at the bytes.
  if (file.type && !ALLOWED_FILE_TYPES.includes(file.type)) {
    throw new ApiError(
      'UNSUPPORTED_FILE_TYPE',
      'Only PNG, JPEG, GIF and WebP images and PDF files can be uploaded.',
      400,
    )
  }
  const body = new FormData()
  body.append('file', file)
  return api.post<UploadedFile>('/files', body)
}
