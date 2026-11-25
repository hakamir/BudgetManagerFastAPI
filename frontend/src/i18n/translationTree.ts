import i18n from "./index"

type TranslationNode = Record<string, unknown>

const buildTree = (
  node: TranslationNode,
  lines: string[],
  indent = ""
): void => {
  const entries = Object.entries(node)

  entries.forEach(([key, value], index) => {
    const isLast = index === entries.length - 1
    const branch = isLast ? "└── " : "├── "

    const label = typeof value === "string"
      ? `${key}: "${value}"`
      : key

    lines.push(`${indent}${branch}${label}`)

    if (value && typeof value === "object" && !Array.isArray(value)) {
      const nextIndent = indent + (isLast ? "    " : "│   ")
      buildTree(value as TranslationNode, lines, nextIndent)
    }
  })
}

export const logTranslationTree = (): void => {
  const lines: string[] = []

  for (const locale of i18n.global.availableLocales) {
    lines.push(locale)
    buildTree(
      i18n.global.getLocaleMessage(locale) as TranslationNode,
      lines
    )
    lines.push("")
  }

  console.log(lines.join("\n"))
}