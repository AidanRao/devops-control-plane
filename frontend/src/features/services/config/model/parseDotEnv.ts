export interface ParsedDotEnvVariable {
  key: string
  value: string
}

function parseValue(rawValue: string) {
  const value = rawValue.trim()
  if (!value) return ''

  const quote = value[0]
  if ((quote === '"' || quote === "'") && value.endsWith(quote)) {
    const inner = value.slice(1, -1)
    if (quote === "'") return inner
    return inner.replace(/\\(n|r|t|"|\\)/g, (_, escaped: string) => ({
      n: '\n',
      r: '\r',
      t: '\t',
      '"': '"',
      '\\': '\\',
    })[escaped] ?? escaped)
  }

  return value.replace(/\s+#.*$/, '').trimEnd()
}

export function parseDotEnv(content: string): ParsedDotEnvVariable[] {
  const variables = new Map<string, ParsedDotEnvVariable>()
  const lines = content.replace(/^\uFEFF/, '').split(/\r?\n/)

  let pendingKey: string | null = null
  let pendingValue: string[] = []
  let pendingQuote: '"' | "'" | null = null

  for (let index = 0; index < lines.length; index++) {
    let line = lines[index]
    let source = line.trim()

    if (pendingKey !== null && pendingQuote !== null) {
      pendingValue.push(line)
      if (source.endsWith(pendingQuote)) {
        const variable = { key: pendingKey, value: parseValue(pendingValue.join('\n')) }
        variables.delete(pendingKey)
        variables.set(pendingKey, variable)
        pendingKey = null
        pendingValue = []
        pendingQuote = null
      }
      continue
    }

    if (!source || source.startsWith('#')) continue
    if (source.startsWith('export ')) source = source.slice(7).trimStart()

    const separatorIndex = source.indexOf('=')
    if (separatorIndex < 1) throw new Error(`第 ${index + 1} 行不是有效的 KEY=VALUE`)

    const key = source.slice(0, separatorIndex).trim()
    if (!key || /\s|=/.test(key)) throw new Error(`第 ${index + 1} 行的变量名无效`)

    const rawValue = source.slice(separatorIndex + 1)
    const firstChar = rawValue.trimStart()[0]

    if ((firstChar === '"' || firstChar === "'") && !rawValue.trim().endsWith(firstChar)) {
      pendingKey = key
      pendingValue = [rawValue]
      pendingQuote = firstChar
    } else {
      const variable = { key, value: parseValue(rawValue) }
      variables.delete(key)
      variables.set(key, variable)
    }
  }

  if (pendingKey !== null) {
    throw new Error(`变量 ${pendingKey} 的值缺少闭合引号`)
  }

  return [...variables.values()]
}
