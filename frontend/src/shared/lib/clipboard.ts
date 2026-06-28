import { useClipboard } from '@vueuse/core'

export function useCopyText() {
  const clipboard = useClipboard({ legacy: true })

  async function copyText(text: string) {
    await clipboard.copy(text)
  }

  return {
    copyText,
    copied: clipboard.copied,
    isSupported: clipboard.isSupported,
  }
}
