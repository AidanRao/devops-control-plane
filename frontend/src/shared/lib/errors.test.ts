import { describe, expect, it } from 'vitest'
import { getErrorMessage } from './errors'

describe('getErrorMessage', () => {
  it('reads FastAPI string detail', () => {
    expect(getErrorMessage({ response: { data: { detail: 'bad request' } } }, 'fallback')).toBe(
      'bad request',
    )
  })

  it('reads object detail message', () => {
    expect(
      getErrorMessage(
        { response: { data: { detail: { message: 'validation failed' } } } },
        'fallback',
      ),
    ).toBe('validation failed')
  })

  it('falls back to Error.message', () => {
    expect(getErrorMessage(new Error('network down'), 'fallback')).toBe('network down')
  })

  it('falls back to the provided message', () => {
    expect(getErrorMessage({}, 'fallback')).toBe('fallback')
  })
})
