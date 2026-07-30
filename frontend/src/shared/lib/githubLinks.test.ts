import { describe, expect, it } from 'vitest'
import {
  githubBranchUrl,
  githubCommitUrl,
  shortCommitSha,
} from './githubLinks'

describe('GitHub source links', () => {
  it('uses the conventional seven-character commit id for display', () => {
    expect(shortCommitSha('60d0e2fa9bb7ba6fadededfe267c9dc849ed3628'))
      .toBe('60d0e2f')
  })

  it('builds commit and branch links from a repository full name', () => {
    expect(githubCommitUrl(
      'AidanRao/SmartCV',
      '505667f908a67057e29dfe5c015f2c6b380f12ad',
    )).toBe(
      'https://github.com/AidanRao/SmartCV/commit/505667f908a67057e29dfe5c015f2c6b380f12ad',
    )
    expect(githubBranchUrl('AidanRao/homepage', 'main'))
      .toBe('https://github.com/AidanRao/homepage/tree/main')
    expect(githubBranchUrl('AidanRao/SmartCV', 'feature/source links'))
      .toBe('https://github.com/AidanRao/SmartCV/tree/feature/source%20links')
  })

  it('does not create links without a valid repository or source value', () => {
    expect(githubCommitUrl('', 'abc1234')).toBe('')
    expect(githubCommitUrl('invalid', 'abc1234')).toBe('')
    expect(githubBranchUrl('AidanRao/SmartCV', '')).toBe('')
  })
})
