import {getActivePinia} from "pinia";

export const resetAllStores = () => {
    const pinia = getActivePinia()
    if (!pinia) return

    // @ts-expect-error _s is Pinia's internal store registry, undocumented but stable
    pinia._s.forEach((store) => {
        if (typeof store.reset === "function") {
            store.reset()
        }
    })
}