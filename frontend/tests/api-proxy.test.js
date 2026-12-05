import assert from 'node:assert/strict'
import { test } from 'node:test'
import process from 'node:process'

import handler from '../api/proxy.js'

function createResponse() {
  return {
    headers: {},
    statusCode: null,
    body: null,
    setHeader(name, value) {
      this.headers[name.toLowerCase()] = value
    },
    status(code) {
      this.statusCode = code
      return this
    },
    send(body) {
      this.body = body
      return this
    },
    json(body) {
      this.body = body
      return this
    },
  }
}

test('proxies API path, query, method, and JSON body to the backend', async () => {
  const originalBackendUrl = process.env.BACKEND_API_URL
  const originalFetch = globalThis.fetch
  process.env.BACKEND_API_URL = 'https://backend.example.test'

  let proxiedUrl
  let proxiedOptions
  globalThis.fetch = async (url, options) => {
    proxiedUrl = String(url)
    proxiedOptions = options
    return new Response('created', {
      status: 201,
      headers: { 'content-type': 'text/plain' },
    })
  }

  try {
    const response = createResponse()
    await handler(
      {
        method: 'POST',
        url: '/api/proxy?proxyPath=reports&source=web',
        headers: { 'content-type': 'application/json' },
        body: { issue_type: 'leak' },
      },
      response
    )

    assert.equal(
      proxiedUrl,
      'https://backend.example.test/api/reports?source=web'
    )
    assert.equal(proxiedOptions.method, 'POST')
    assert.deepEqual(JSON.parse(proxiedOptions.body), { issue_type: 'leak' })
    assert.equal(response.statusCode, 201)
    assert.equal(response.body.toString(), 'created')
  } finally {
    globalThis.fetch = originalFetch
    if (originalBackendUrl === undefined) {
      delete process.env.BACKEND_API_URL
    } else {
      process.env.BACKEND_API_URL = originalBackendUrl
    }
  }
})

test('rejects unsupported methods without contacting the backend', async () => {
  const originalFetch = globalThis.fetch
  globalThis.fetch = async () => {
    throw new Error('fetch should not be called')
  }

  try {
    const response = createResponse()
    await handler(
      { method: 'DELETE', url: '/api/reports', headers: {} },
      response
    )

    assert.equal(response.statusCode, 405)
    assert.deepEqual(response.body, { detail: 'Method not allowed.' })
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('rejects paths outside the backend API route namespace', async () => {
  const originalBackendUrl = process.env.BACKEND_API_URL
  process.env.BACKEND_API_URL = 'https://backend.example.test'

  try {
    const response = createResponse()
    await handler(
      {
        method: 'GET',
        url: '/api/proxy?proxyPath=../admin',
        headers: {},
      },
      response
    )

    assert.equal(response.statusCode, 404)
    assert.deepEqual(response.body, { detail: 'API route not found.' })
  } finally {
    if (originalBackendUrl === undefined) {
      delete process.env.BACKEND_API_URL
    } else {
      process.env.BACKEND_API_URL = originalBackendUrl
    }
  }
})
