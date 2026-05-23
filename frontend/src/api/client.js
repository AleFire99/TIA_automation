const BASE = '/api'

const get = (path) =>
  fetch(`${BASE}${path}`).then(r => { if (!r.ok) throw new Error(r.statusText); return r.json() })

const post = (path, data) =>
  fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }).then(r => { if (!r.ok) throw new Error(r.statusText); return r.json() })

const patch = (path, data) =>
  fetch(`${BASE}${path}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  }).then(r => { if (!r.ok) throw new Error(r.statusText); return r.json() })

const del = (path) =>
  fetch(`${BASE}${path}`, { method: 'DELETE' })
    .then(r => { if (!r.ok) throw new Error(r.statusText); return r.json() })

const upload = (path, file) => {
  const fd = new FormData()
  fd.append('file', file)
  return fetch(`${BASE}${path}`, { method: 'POST', body: fd })
    .then(r => { if (!r.ok) throw new Error(r.statusText); return r.json() })
}

/** POST /api/pipeline/run and stream SSE events.
 *  onEvent(event) called for each parsed event object.
 *  Returns a cleanup function. */
const streamPipeline = (onEvent) => {
  const ctrl = new AbortController()
  fetch(`${BASE}/pipeline/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({}),
    signal: ctrl.signal,
  }).then(async r => {
    const reader = r.body.getReader()
    const dec = new TextDecoder()
    let buf = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buf += dec.decode(value, { stream: true })
      const parts = buf.split('\n\n')
      buf = parts.pop()
      for (const part of parts) {
        const line = part.trim()
        if (line.startsWith('data: ')) {
          try { onEvent(JSON.parse(line.slice(6))) } catch {}
        }
      }
    }
  }).catch(() => {})

  return () => ctrl.abort()
}

const browseFolder = (title = 'Select folder') =>
  get(`/dialog/browse-folder?title=${encodeURIComponent(title)}`).then(r => r.path || '')

const browseFile = (title = 'Select file', filter = 'All files|*.*') =>
  get(`/dialog/browse-file?title=${encodeURIComponent(title)}&filter=${encodeURIComponent(filter)}`).then(r => r.path || '')

/** Trigger a file download from an API endpoint (POST or GET). */
const downloadFile = async (path, method = 'POST', body = undefined) => {
  const opts = { method }
  if (body !== undefined) {
    opts.headers = { 'Content-Type': 'application/json' }
    opts.body = JSON.stringify(body)
  }
  const r = await fetch(`${BASE}${path}`, opts)
  if (!r.ok) {
    const text = await r.text()
    let msg = r.statusText
    try { msg = JSON.parse(text).detail || msg } catch {}
    throw new Error(msg)
  }
  const blob = await r.blob()
  const cd = r.headers.get('content-disposition') || ''
  const match = cd.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/)
  const filename = match ? match[1].replace(/['"]/g, '') : 'download'
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  URL.revokeObjectURL(url)
}

export { get, post, patch, del, upload, streamPipeline, browseFolder, browseFile, downloadFile }
