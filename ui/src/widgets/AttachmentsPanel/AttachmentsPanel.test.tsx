import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { App } from 'antd'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Attachment } from '@/entities/Attachment'
import { AttachmentsPanel } from './AttachmentsPanel'

vi.mock('@/shared/lib/language', async () => {
  const { translate } = await import('@/shared/lib/i18n')
  return {
    useLanguageContext: () => ({
      language: 'en' as const,
      setLanguage: vi.fn(),
      t: (key: Parameters<typeof translate>[1], params?: Record<string, string | number>) =>
        translate('en', key, params),
    }),
  }
})

const deleteAttachment = vi.fn()

vi.mock('@/entities/Attachment', () => ({
  useDeleteAttachmentMutation: () => [deleteAttachment],
}))

vi.mock('@/shared/api', async (importOriginal) => {
  const { errorMessage, getErrorCode } = await importOriginal<typeof import('@/shared/api')>()
  return { API_BASE_URL: '', getAccessToken: () => 'test-token', errorMessage, getErrorCode }
})

const attachment = (over: Partial<Attachment>): Attachment => ({
  id: 1,
  ticket_id: 1,
  comment_id: null,
  uploader_id: 1,
  filename: 'file',
  mime_type: 'application/octet-stream',
  size_bytes: 10,
  url: '/api/v1/attachments/1',
  created_at: '2026-11-06T00:00:00Z',
  ...over,
})

describe('AttachmentsPanel', () => {
  const fetchMock = vi.fn()
  const createObjectURL = vi.fn<(obj: Blob | MediaSource) => string>(() => 'blob:mock-preview')
  const revokeObjectURL = vi.fn()

  beforeEach(() => {
    // Reset here, not in afterEach: RTL's auto-cleanup unmounts the previous test's tree (and
    // revokes its URLs) after our afterEach would have run.
    vi.clearAllMocks()
    createObjectURL.mockImplementation(() => 'blob:mock-preview')
    // A fresh Response per call: a body can only be read once.
    fetchMock.mockImplementation(
      async () => new Response(new Uint8Array([0x89, 0x50, 0x4e, 0x47])),
    )
    vi.stubGlobal('fetch', fetchMock)
    URL.createObjectURL = createObjectURL
    URL.revokeObjectURL = revokeObjectURL
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('renders no inline image for an SVG, even one typed image/svg+xml', () => {
    const { container } = render(
      <AttachmentsPanel
        attachments={[attachment({ filename: 'x.svg', mime_type: 'image/svg+xml' })]}
      />,
    )
    expect(container.querySelector('img')).toBeNull()
    expect(screen.getByText('x.svg')).toBeInTheDocument()
    expect(fetchMock).not.toHaveBeenCalled()
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it('previews an allowlisted image from a blob URL typed by the server', async () => {
    render(
      <AttachmentsPanel
        attachments={[attachment({ filename: 'shot.png', mime_type: 'image/png' })]}
      />,
    )
    const img = await screen.findByRole('img', { name: 'shot.png' })
    expect(img).toHaveAttribute('src', 'blob:mock-preview')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/v1/attachments/1')
    expect(init.headers).toEqual({ Authorization: 'Bearer test-token' })
    const blob = createObjectURL.mock.calls[0][0] as Blob
    expect(blob.type).toBe('image/png')
  })

  it('revokes the object URL on unmount', async () => {
    const { unmount } = render(
      <AttachmentsPanel
        attachments={[attachment({ filename: 'shot.png', mime_type: 'image/png' })]}
      />,
    )
    await screen.findByRole('img', { name: 'shot.png' })
    expect(revokeObjectURL).not.toHaveBeenCalled()
    unmount()
    expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock-preview')
  })

  it('revokes the old object URL when the attachment changes', async () => {
    const { rerender } = render(
      <AttachmentsPanel attachments={[attachment({ filename: 'a.png', mime_type: 'image/png' })]} />,
    )
    await screen.findByRole('img', { name: 'a.png' })
    createObjectURL.mockReturnValueOnce('blob:second')
    rerender(
      <AttachmentsPanel
        attachments={[
          attachment({ filename: 'a.png', mime_type: 'image/png', url: '/api/v1/attachments/2' }),
        ]}
      />,
    )
    await waitFor(() => expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock-preview'))
    await waitFor(() =>
      expect(screen.getByRole('img', { name: 'a.png' })).toHaveAttribute('src', 'blob:second'),
    )
  })

  it('a failed download saves nothing and shows the mapped error (WR-UI-07)', async () => {
    fetchMock.mockImplementation(
      async () =>
        new Response(JSON.stringify({ detail: 'raw', code: 'forbidden' }), {
          status: 403,
          headers: { 'Content-Type': 'application/json' },
        }),
    )
    render(
      <App>
        <AttachmentsPanel attachments={[attachment({ filename: 'report.pdf' })]} />
      </App>,
    )
    fireEvent.click(screen.getByText('report.pdf'))
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
    expect(createObjectURL).not.toHaveBeenCalled()
  })

  it('a download that never reaches the server shows the network copy, not an unhandled rejection', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    render(
      <App>
        <AttachmentsPanel attachments={[attachment({ filename: 'report.pdf' })]} />
      </App>,
    )
    fireEvent.click(screen.getByText('report.pdf'))
    expect(
      await screen.findByText("Couldn't reach the server. Check your connection and try again."),
    ).toBeInTheDocument()
  })

  it('a successful download clicks an attached link and revokes the URL only after it', async () => {
    let revokedBeforeTick = -1
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function (this: HTMLAnchorElement) {
        expect(this.isConnected).toBe(true)
        expect(this.download).toBe('report.pdf')
        // Revoking in the same tick as the click can cancel the download (Safari, Firefox).
        queueMicrotask(() => (revokedBeforeTick = revokeObjectURL.mock.calls.length))
      })
    render(
      <App>
        <AttachmentsPanel attachments={[attachment({ filename: 'report.pdf' })]} />
      </App>,
    )
    fireEvent.click(screen.getByText('report.pdf'))
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1))
    await waitFor(() => expect(revokedBeforeTick).toBe(0))
    await waitFor(() => expect(revokeObjectURL).toHaveBeenCalledWith('blob:mock-preview'))
    expect(document.querySelector('a[download]')).toBeNull()
    click.mockRestore()
  })

  it('a failed delete shows the mapped error toast (WR-UI-07)', async () => {
    deleteAttachment.mockReturnValue({
      unwrap: () => Promise.reject({ status: 403, data: { detail: 'raw', code: 'forbidden' } }),
    })
    const onChanged = vi.fn()
    render(
      <App>
        <AttachmentsPanel attachments={[attachment({ filename: 'report.pdf' })]} onChanged={onChanged} />
      </App>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Delete report.pdf' }))
    expect(await screen.findByText('Only a lead can do that.')).toBeInTheDocument()
    expect(onChanged).not.toHaveBeenCalled()
  })
})
