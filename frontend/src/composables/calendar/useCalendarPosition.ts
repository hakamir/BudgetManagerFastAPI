import {onBeforeUnmount, onMounted, type Ref, ref} from 'vue'

/**
 * Open/close the popover, its fixed position (recalculated on scroll/resize), and close on the outside click.
 * Extracted from the initial draft, reusable by the 3 calendars via BaseCalendar.
 */
export function useCalendarPosition(
    triggerRef: Ref<HTMLElement | null>,
    popoverRef: Ref<HTMLElement | null>,
) {
  const isOpen = ref(false)
  const position = ref({top: '0px', left: '0px'})

  const updatePosition = () => {
    if (!triggerRef.value) return
    const rect = triggerRef.value.getBoundingClientRect()
    position.value = {top: `${rect.bottom + 8}px`, left: `${rect.left}px`}
  }

  const open = () => {
    isOpen.value = true
    updatePosition()
  }

  const close = () => {
    isOpen.value = false
  }

  const toggle = () => (isOpen.value ? close() : open())

  const handleClickOutside = (event: MouseEvent) => {
    if (!isOpen.value) return
    const target = event.target as Node
    if (!triggerRef.value?.contains(target) && !popoverRef.value?.contains(target)) {
      close()
    }
  }

  onMounted(() => {
    document.addEventListener('mousedown', handleClickOutside)
    window.addEventListener('resize', updatePosition)
    // capture: true to intercept also the scroll of scrollable parents
    window.addEventListener('scroll', updatePosition, true)
  })

  onBeforeUnmount(() => {
    document.removeEventListener('mousedown', handleClickOutside)
    window.removeEventListener('resize', updatePosition)
    window.removeEventListener('scroll', updatePosition, true)
  })

  return {isOpen, position, open, close, toggle}
}