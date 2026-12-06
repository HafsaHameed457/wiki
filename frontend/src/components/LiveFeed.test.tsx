import { describe, expect, it, beforeEach, afterEach, vi } from 'vitest'
import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import LiveFeed from './LiveFeed'

afterEach(cleanup)

// Stub WebSocket so LiveFeed mounts without connecting to localhost:8000.
// Tests drive the component by calling triggerMessage on the captured instance.
class FakeWS {
  static last: FakeWS | null = null
  onmessage: ((e: { data: string }) => void) | null = null
  readyState = 1
  send = vi.fn()
  close = vi.fn()
  addEventListener = vi.fn()
  removeEventListener = vi.fn()
  constructor() {
    FakeWS.last = this
  }
  triggerMessage(data: string) {
    this.onmessage?.({ data } as any)
  }
}

vi.stubGlobal('WebSocket', FakeWS as any)

function edit(title: string, wiki: string) {
  return JSON.stringify({ title, wiki, user: 'Editor', comment: 'c', timestamp: 1 })
}

function send(ws: FakeWS, data: string) {
  act(() => {
    ws.triggerMessage(data)
  })
}

// Each edit renders as one <li>. Scope queries to the current render container so
// stale LiveFeeds from earlier tests are not matched.
function findLi(container: HTMLElement, title: string, wiki: string) {
  const li = Array.from(container.querySelectorAll('li')).find(
    (el) => el.textContent!.includes(title) && el.textContent!.includes(wiki),
  )
  if (!li) throw new Error(`no list item containing ${title} / ${wiki}`)
  return li
}
function refuteLi(container: HTMLElement, title: string, wiki: string) {
  return Array.from(container.querySelectorAll('li')).find(
    (el) => el.textContent!.includes(title) && el.textContent!.includes(wiki),
  )
}

describe('LiveFeed wiki filtering', () => {
  beforeEach(() => {
    FakeWS.last = null
  })

  it('shows all edits when no wiki filter is set', () => {
    const { container } = render(<LiveFeed />)
    const ws = FakeWS.last
    expect(ws).not.toBeNull()
    send(ws!, edit('Mars', 'enwiki'))
    send(ws!, edit('Energiewende', 'dewiki'))
    send(ws!, edit('London', 'enwiki'))
    expect(findLi(container, 'Mars', 'enwiki')).toBeInTheDocument()
    expect(findLi(container, 'Energiewende', 'dewiki')).toBeInTheDocument()
    expect(findLi(container, 'London', 'enwiki')).toBeInTheDocument()
  })

  it('filters the feed to the selected wiki', async () => {
    const { container } = render(<LiveFeed />)
    const ws = FakeWS.last
    expect(ws).not.toBeNull()
    send(ws!, edit('Mars', 'enwiki'))
    send(ws!, edit('Energiewende', 'dewiki'))
    send(ws!, edit('London', 'enwiki'))

    const input = screen.getAllByTestId('wiki-filter')[0]
    await userEvent.type(input, 'enwiki')

    expect(findLi(container, 'Mars', 'enwiki')).toBeInTheDocument()
    expect(findLi(container, 'London', 'enwiki')).toBeInTheDocument()
    expect(refuteLi(container, 'Energiewende', 'dewiki')).toBeUndefined()
  })

  it('clears the filter when the input is emptied', async () => {
    const { container } = render(<LiveFeed />)
    const ws = FakeWS.last
    expect(ws).not.toBeNull()
    send(ws!, edit('Mars', 'enwiki'))
    send(ws!, edit('Energiewende', 'dewiki'))

    const input = screen.getAllByTestId('wiki-filter')[0]
    await userEvent.type(input, 'enwiki')
    expect(refuteLi(container, 'Energiewende', 'dewiki')).toBeUndefined()

    await userEvent.clear(input)
    expect(findLi(container, 'Mars', 'enwiki')).toBeInTheDocument()
    expect(findLi(container, 'Energiewende', 'dewiki')).toBeInTheDocument()
  })
})
