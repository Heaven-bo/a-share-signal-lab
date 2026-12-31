import { request, describe } from './http'

// One in-flight request per component. A changed key invalidates its previous response.
export function resource<T>(key: () => string, interval: number | ((v: T | null) => number) = 0) {
  let data = $state.raw<T | null>(null),
    error = $state(''),
    loading = $state(false),
    revision = $state(0)
  let previous = ''
  $effect(() => {
    const url = key()
    void revision
    if (url !== previous) {
      previous = url
      data = null
    }
    error = ''
    if (!url) {
      loading = false
      return
    }
    const controller = new AbortController()
    let timer: number | undefined
    async function load() {
      loading = true
      try {
        const result = await request<T>(url, { signal: controller.signal })
        if (controller.signal.aborted) return
        data = result
        error = ''
      } catch (e) {
        if (!controller.signal.aborted) error = describe(e)
      } finally {
        if (!controller.signal.aborted) {
          loading = false
          const delay = typeof interval === 'function' ? interval(data) : interval
          if (delay > 0 && !document.hidden) timer = window.setTimeout(load, delay)
        }
      }
    }
    function visibility() {
      if (document.hidden) clearTimeout(timer)
      else if (!loading && interval) void load()
    }
    const refresh = () => {
      revision++
    }
    window.addEventListener('radar:refresh', refresh)
    document.addEventListener('visibilitychange', visibility)
    void load()
    return () => {
      window.removeEventListener('radar:refresh', refresh)
      document.removeEventListener('visibilitychange', visibility)
      controller.abort()
      clearTimeout(timer)
    }
  })
  return {
    get data() {
      return data
    },
    get error() {
      return error
    },
    get loading() {
      return loading
    },
    reload() {
      revision++
    },
  }
}
