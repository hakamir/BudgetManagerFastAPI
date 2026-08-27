export const getLocale = () => {
    const localeMap: Record<string, string> = {
        fr: 'fr-FR',
        en: 'en-US',
        de: 'de-DE',
        es: 'es-ES',
        it: 'it-IT',
        pt: 'pt-PT',
        nl: 'nl-NL',
    }
    return localeMap[navigator.language] ?? navigator.language
}