import { describe, expect, it } from 'vitest'
import { locatePage, pageSections, switchDestination } from '@/components/sidebar/page-sections'

const sections = (allowedSurfaces: string[] | null = null) =>
  pageSections({ t: key => key, zh: false, allowedSurfaces, isAvailable: () => false })

describe('page sections', () => {
  it('has the home shelf and the account shelf only', () => {
    expect(sections().map(section => [section.id, Boolean(section.account)])).toEqual([
      ['home', false],
      ['personalization', true],
    ])
  })

  it('places pages under their shelf', () => {
    expect(locatePage('/chat', sections())?.section.id).toBe('home')
    expect(locatePage('/chat/s1', sections())?.page.href).toBe('/chat')
    expect(locatePage('/calendar', sections())?.section.id).toBe('home')
    expect(locatePage('/memory', sections())?.page.account).toBe(true)
    expect(locatePage('/memory/l1', sections())?.page.href).toBe('/memory')
  })

  it('never links removed pages', () => {
    const hrefs = sections().flatMap(section => section.pages.map(page => page.href))
    for (const gone of ['/kanban', '/co-writer', '/learning', '/space', '/partners', '/agents', '/whisper']) {
      expect(hrefs).not.toContain(gone)
    }
  })

  it('switches workspace onto the same page', () => {
    expect(switchDestination('/chat/s1')).toBe('/chat')
  })
})
