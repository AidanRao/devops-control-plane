import type { App } from 'vue'
import ElementPlus from 'element-plus'
import { createPinia } from 'pinia'
import { router } from '@/app/router'

export function installAppProviders(app: App<Element>) {
  app.use(createPinia())
  app.use(router)
  app.use(ElementPlus)
}
