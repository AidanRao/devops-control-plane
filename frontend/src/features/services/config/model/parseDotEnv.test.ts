import { describe, expect, it } from 'vitest'
import { parseDotEnv } from './parseDotEnv'

describe('parseDotEnv', () => {
  it('parses comments, export, quotes and empty values', () => {
    expect(parseDotEnv(`
# comment
APP_ENV=production
export API_URL="https://example.com?a=1"
EMPTY=
LABEL='hello world'
PORT=8080 # inline comment
`)).toEqual([
      { key: 'APP_ENV', value: 'production' },
      { key: 'API_URL', value: 'https://example.com?a=1' },
      { key: 'EMPTY', value: '' },
      { key: 'LABEL', value: 'hello world' },
      { key: 'PORT', value: '8080' },
    ])
  })

  it('keeps the last duplicate and reports malformed lines', () => {
    expect(parseDotEnv('TOKEN=old\nTOKEN=new')).toEqual([{ key: 'TOKEN', value: 'new' }])
    expect(() => parseDotEnv('INVALID')).toThrow('第 1 行')
  })

  it('parses multi-line quoted values like RSA keys', () => {
    expect(parseDotEnv(`
SIMPLE=value
PRIVATE_KEY="-----BEGIN RSA PRIVATE KEY-----
line1
line2
-----END RSA PRIVATE KEY-----"
AFTER=done
`)).toEqual([
      { key: 'SIMPLE', value: 'value' },
      { key: 'PRIVATE_KEY', value: '-----BEGIN RSA PRIVATE KEY-----\nline1\nline2\n-----END RSA PRIVATE KEY-----' },
      { key: 'AFTER', value: 'done' },
    ])
  })

  it('parses multi-line single-quoted values', () => {
    expect(parseDotEnv(`
MULTILINE='line1
line2
line3'
`)).toEqual([
      { key: 'MULTILINE', value: 'line1\nline2\nline3' },
    ])
  })

  it('reports error for unclosed quotes', () => {
    expect(() => parseDotEnv('KEY="value\nwithout\nclosing')).toThrow('缺少闭合引号')
  })
})
