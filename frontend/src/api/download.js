import { api } from './client'

// Downloads a protected file (CSV) from Django.
export async function downloadFile(path, filename) {
  const blob = await api(path, { file: true })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
  URL.revokeObjectURL(link.href)
}
