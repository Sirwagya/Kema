import { describe, expect, it } from 'vitest'
import { preprocessMarkdown } from './MarkdownBody'

describe('preprocessMarkdown', () => {
  it('turns lenticular citations into document links', () => {
    expect(preprocessMarkdown('Window is Tuesday 【D003】.')).toContain('[D003](/documents/D003)')
  })

  it('links meeting notes to the library', () => {
    expect(preprocessMarkdown('See 【N001】')).toContain('[N001](/library?meeting=N001)')
  })

  it('leaves code spans untouched', () => {
    const src = 'Use `【D003】` literally'
    expect(preprocessMarkdown(src)).toBe(src)
  })

  it('normalizes the "(D003)(/documents/D003)" slip into one link', () => {
    expect(preprocessMarkdown('ok (D003)(/documents/D003)')).toContain('[D003](/documents/D003)')
  })

  it('replaces <br> inside table rows only', () => {
    const out = preprocessMarkdown('| a<br>b |\ntext<br>keep')
    expect(out).toContain('| a · b |')
    expect(out).toContain('text<br>keep')
  })
})
