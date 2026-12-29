/**
 * Frontend 共通の HTTP 通信基盤（api.ts / research.ts 共通）。
 * `X-Navi-Contract` ヘッダ検証、FastAPI の `detail` 抽出、JSON パース、Abort 伝播を一元化する。
 */
import { CONTRACT_VERSION } from './apiTypes'
import { isRecord, isString } from './storage'

export const API_BASE = '/api'
export const CONTRACT_HEADER = 'X-Navi-Contract'

export type HttpErrorKind = 'http' | 'network' | 'shape'

export class HttpClientError extends Error {
  readonly kind: HttpErrorKind
  readonly status: number | null
  readonly detail: string | null

  constructor(kind: HttpErrorKind, status: number | null, detail: string | null, message: string, cause?: unknown) {
    super(message, { cause })
    this.name = 'HttpClientError'
    this.kind = kind
    this.status = status
    this.detail = detail
  }
}

export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === 'AbortError'
}

/** 応答の detail（FastAPI の既定 {"detail": …}）。読めなければ null */
async function readDetail(res: Response): Promise<string | null> {
  let body: unknown
  try {
    body = await res.json()
  } catch {
    return null
  }
  if (!isRecord(body) || body.detail === undefined) return null
  return isString(body.detail) ? body.detail : JSON.stringify(body.detail)
}

export interface FetchJsonOptions {
  /** `204 No Content` 時に `null` を返す */
  allowNoContent?: boolean
  /** `true` のとき `API_BASE` を前置せず `path` をそのまま使用する */
  rawPath?: boolean
}

export async function fetchJson(
  path: string,
  init: RequestInit,
  what: string,
  options: FetchJsonOptions = {},
): Promise<unknown> {
  const url = options.rawPath ? path : `${API_BASE}${path}`
  let res: Response
  try {
    res = await fetch(url, { ...init, headers: { Accept: 'application/json', ...init.headers } })
  } catch (err) {
    if (isAbortError(err)) throw err
    throw new HttpClientError('network', null, null, `${what}: サーバーにつながりません`, err)
  }

  const contract = res.headers.get(CONTRACT_HEADER)
  if (contract !== null && contract !== CONTRACT_VERSION) {
    console.warn(`${what}: 約束の版が違います（受け取った ${contract}、画面は ${CONTRACT_VERSION}）`)
  }

  if (!res.ok) {
    const detail = await readDetail(res)
    throw new HttpClientError('http', res.status, detail, `${what}: HTTP ${res.status}`)
  }

  if (options.allowNoContent && res.status === 204) return null

  try {
    return (await res.json()) as unknown
  } catch (err) {
    if (isAbortError(err)) throw err
    throw new HttpClientError('shape', res.status, null, `${what}: 応答が JSON ではありません`, err)
  }
}

export function sendBeaconJson(path: string, payload: unknown): boolean {
  // sendBeacon はヘッダを付けられないため CORS の単純型 text/plain で送る
  const blob = new Blob([JSON.stringify(payload)], { type: 'text/plain;charset=UTF-8' })
  return navigator.sendBeacon(path, blob)
}
