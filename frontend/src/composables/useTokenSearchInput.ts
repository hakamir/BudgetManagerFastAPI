import {ref, computed, nextTick} from "vue"

export const SEARCH_PREFIXES = ["label", "description", "category", "group", "amount", "date"] as const
export type SearchPrefix = typeof SEARCH_PREFIXES[number]

const CHIP_CLASSES =
    "inline-flex items-center align-middle mx-0.5 px-1.5 py-0.5 rounded-md " +
    "bg-zinc-200/70 dark:bg-white/10 text-zinc-500 dark:text-zinc-400 " +
    "text-[11px] font-medium leading-none select-none"

function makeChip(field: SearchPrefix): HTMLSpanElement {
    const chip = document.createElement("span")
    chip.contentEditable = "false"
    chip.dataset.field = field
    chip.className = CHIP_CLASSES
    chip.textContent = `${field}:`
    return chip
}

export function useTokenSearchInput() {
    const editorRef = ref<HTMLDivElement | null>(null)
    const rawValue = ref("")

    const isEmpty = computed(() => rawValue.value.trim().length === 0)

    const serialize = (): string => {
        const el = editorRef.value
        if (!el) return ""
        let out = ""
        el.childNodes.forEach((node) => {
            if (node.nodeType === Node.TEXT_NODE) {
                out += (node.textContent ?? "").replace(/\u200B/g, "")
            } else if (node instanceof HTMLElement && node.dataset.field) {
                out += `${node.dataset.field}:`
            }
        })
        return out
    }

    const sync = () => {
        rawValue.value = serialize()
    }

    // Looks at the text node right before the caret; if the current
    // comma-separated segment is exactly "prefix:", swaps it for a chip.
    const tryConvertPrefix = () => {
        const el = editorRef.value
        const selection = window.getSelection()
        if (!el || !selection || selection.rangeCount === 0) return

        const range = selection.getRangeAt(0)
        const node = range.startContainer
        if (node.nodeType !== Node.TEXT_NODE) return

        const text = node.textContent ?? ""
        const caret = range.startOffset
        const before = text.slice(0, caret)

        const lastComma = before.lastIndexOf(",")
        const segment = before.slice(lastComma + 1)
        const trimmed = segment.trimStart()
        const leadingSpace = segment.length - trimmed.length

        const match = trimmed.match(/^([a-z]+):$/i)
        if (!match) return

        const prefix = match[1].toLowerCase()
        if (!(SEARCH_PREFIXES as readonly string[]).includes(prefix)) return

        const segmentStart = lastComma + 1 + leadingSpace
        const afterCaret = text.slice(caret)

        node.textContent = text.slice(0, segmentStart)

        const parent = node.parentNode
        if (!parent) return

        const chip = makeChip(prefix as SearchPrefix)
        const afterText = document.createTextNode(afterCaret || "\u200B")

        parent.insertBefore(chip, node.nextSibling)
        parent.insertBefore(afterText, chip.nextSibling)

        const newRange = document.createRange()
        newRange.setStart(afterText, 0)
        newRange.collapse(true)

        selection.removeAllRanges()
        selection.addRange(newRange)

        sync()
    }

    const onInput = () => {
        tryConvertPrefix()
        sync()
    }

    // Safety net: most browsers already delete an atomic contenteditable="false"
    // span as a single unit on backspace, but this guarantees it cross-browser.
    const onKeydown = (e: KeyboardEvent) => {
        if (e.key !== "Backspace") return
        const selection = window.getSelection()
        if (!selection || selection.rangeCount === 0 || !selection.isCollapsed) return

        const {startContainer, startOffset} = selection.getRangeAt(0)
        if (startOffset !== 0) return

        const prev =
            startContainer.nodeType === Node.TEXT_NODE
                ? startContainer.previousSibling
                : startContainer.childNodes[startOffset - 1] ?? null

        if (prev instanceof HTMLElement && prev.dataset.field) {
            e.preventDefault()
            prev.remove()
            sync()
        }
    }

    // Forces plain-text paste so no foreign markup/formatting ends up inside
    // the editable region.
    const onPaste = (e: ClipboardEvent) => {
        e.preventDefault()
        const text = e.clipboardData?.getData("text/plain") ?? ""
        document.execCommand("insertText", false, text)
    }

    const insertToken = (field: SearchPrefix, value: string) => {
        const el = editorRef.value
        if (!el || !value.trim()) return

        if (el.textContent && el.textContent.trim().length > 0) {
            el.appendChild(document.createTextNode(","))
        }

        el.appendChild(makeChip(field))
        el.appendChild(document.createTextNode(value.trim()))

        sync()
    }

    const clear = () => {
        if (editorRef.value) editorRef.value.innerHTML = ""
        rawValue.value = ""
    }

    const focusEditor = async () => {
        await nextTick()
        editorRef.value?.focus()
    }

    return {editorRef, rawValue, isEmpty, onInput, onKeydown, onPaste, insertToken, clear, focusEditor}
}