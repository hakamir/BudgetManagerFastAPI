import {onBeforeUnmount, onMounted, ref, type Ref} from 'vue'

/**
 * Tracks the content-box size of an element via ResizeObserver.
 * Used by BaseChart to make the SVG width responsive to its container.
 */
export const useElementSize = (target: Ref<HTMLElement | null>) => {
    const width = ref(0)
    const height = ref(0)
    let observer: ResizeObserver | null = null

    const update = (entry?: ResizeObserverEntry) => {
        const box = entry?.contentRect
        if (box) {
            width.value = box.width
            height.value = box.height
        } else if (target.value) {
            width.value = target.value.clientWidth
            height.value = target.value.clientHeight
        }
    }

    onMounted(() => {
        if (!target.value) return
        update()
        observer = new ResizeObserver(([entry]) => update(entry))
        observer.observe(target.value)
    })

    onBeforeUnmount(() => observer?.disconnect())

    return {width, height}
}