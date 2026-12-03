import {createI18n} from 'vue-i18n'
import enCommon from './locales/en-US/common/index.ts'
import frCommon from './locales/fr-FR/common/index.ts'
import enDashboard from './locales/en-US/dashboard/index.ts'
import frDashboard from './locales/fr-FR/dashboard/index.ts'

export const SUPPORTED_LOCALES = ["en-US", "fr-FR"] as const

export type AppLocale = typeof SUPPORTED_LOCALES[number]

const messages = {
  "en-US": {
    common: enCommon,
    dashboard: enDashboard
  },
  "fr-FR": {
    common: frCommon,
    dashboard: frDashboard
  }
}

const i18n = createI18n({
    legacy: false,
    locale: 'en-US',
    fallbackLocale: 'en-US',
    messages,
    globalInjection: false,
  }
)

export const setLocale = (locale: string): void => {
  i18n.global.locale.value = SUPPORTED_LOCALES.includes(locale as AppLocale)
    ? locale as AppLocale
    : "en-US"
}

export const getCurrentLocale = (): AppLocale => {
  return i18n.global.locale.value
}

export default i18n