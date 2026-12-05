import { Buffer } from 'node:buffer'
import process from 'node:process'

const allowedMethods = new Set(['GET', 'POST', 'PATCH'])
const forwardedHeaders = ['accept', 'authorization', 'content-type']
const routePattern = /^[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*$/

export default async function handler(request, response) {
  const method = request.method || 'GET'
  if (!allowedMethods.has(method)) {
    response.setHeader('Allow', [...allowedMethods].join(', '))
    return response.status(405).json({ detail: 'Method not allowed.' })
  }

  const backendOrigin = process.env.BACKEND_API_URL
  if (!backendOrigin) {
    return response
      .status(500)
      .json({ detail: 'The backend API is not configured.' })
  }

  let baseUrl
  let requestUrl
  try {
    baseUrl = new URL(backendOrigin)
    if (
      baseUrl.pathname !== '/' ||
      baseUrl.search ||
      baseUrl.hash ||
      (process.env.NODE_ENV === 'production' && baseUrl.protocol !== 'https:')
    ) {
      throw new Error('BACKEND_API_URL must be an HTTPS origin.')
    }

    requestUrl = new URL(request.url, 'https://frontend.invalid')
  } catch {
    return response
      .status(500)
      .json({ detail: 'BACKEND_API_URL must be a valid backend origin.' })
  }

  const rewrittenPath = requestUrl.searchParams.get('proxyPath')
  const requestPath = rewrittenPath
    ? `/api/${rewrittenPath}`
    : requestUrl.pathname
  const apiPath = requestPath.startsWith('/api/')
    ? requestPath.slice('/api/'.length)
    : ''

  if (!routePattern.test(apiPath)) {
    return response.status(404).json({ detail: 'API route not found.' })
  }

  const targetUrl = new URL(`/api/${apiPath}`, baseUrl.origin)
  const query = new URLSearchParams(requestUrl.searchParams)
  query.delete('proxyPath')
  targetUrl.search = query.toString()

  const headers = {}
  for (const header of forwardedHeaders) {
    const value = request.headers[header]
    if (typeof value === 'string') {
      headers[header] = value
    }
  }

  const options = { method, headers }
  if (method !== 'GET' && request.body !== undefined) {
    options.body =
      typeof request.body === 'string' || Buffer.isBuffer(request.body)
        ? request.body
        : JSON.stringify(request.body)
    if (!headers['content-type']) {
      headers['content-type'] = 'application/json'
    }
  }

  try {
    const upstream = await fetch(targetUrl, options)
    const body = Buffer.from(await upstream.arrayBuffer())
    response.setHeader(
      'Content-Type',
      upstream.headers.get('content-type') || 'application/json'
    )
    response.setHeader('Cache-Control', 'no-store')
    return response.status(upstream.status).send(body)
  } catch (error) {
    console.error(`Backend proxy failed (${error.name || 'Error'}).`)
    return response
      .status(502)
      .json({ detail: 'The backend API could not be reached.' })
  }
}
