export function describe(error: unknown) {
  return error instanceof Error ? error.message : '暂时无法访问服务'
}

export async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.method === 'POST') headers.set('X-Radar', '1')
  const response = await fetch(url, { ...init, headers })
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail
    const message =
      typeof detail === 'string'
        ? detail
        : response.status === 422
          ? '请检查输入范围'
          : '请求失败（' + response.status + '）'
    const id = response.headers.get('x-request-id')
    throw new Error(id ? message + ' · 请求 ' + id.slice(0, 8) : message)
  }
  return response.json()
}
