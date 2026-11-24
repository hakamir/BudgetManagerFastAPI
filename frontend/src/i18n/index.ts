import {createI18n} from 'vue-i18n'
import enCommon from './locales/en/common/index.ts'
import frCommon from './locales/fr/common/index.ts'
import enDashboard from './locales/en/dashboard/index.ts'
import frDashboard from './locales/fr/dashboard/index.ts'

const messages = {
  en: {
    common: enCommon,
    dashboard: enDashboard
  },
  fr: {
    common: frCommon,
    dashboard: frDashboard
  }
}

const i18n = createI18n({
  legacy: false,
  locale: 'en',
  fallbackLocale: 'en',
  messages,
  globalInjection: false,
  }
)

export default i18n