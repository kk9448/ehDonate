// Both holdings pages use the same snapshot for each Beijing calendar month.
async function holdingsSnapshot(force = false, onPreview) {
 const key = 'ehDonate.holdings.v1'
 const month = new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 7)
 let cached
 try {
  const saved = JSON.parse(localStorage.getItem(key))
  if (Array.isArray(saved?.data?.cards) && saved.data.cards.length && Array.isArray(saved.ext?.cards)) cached = saved
 } catch {}
 if (!force && cached?.month === month) return cached
 if (cached) onPreview?.(cached)
 else onPreview?.()
 const read = async url => {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), 60000)
  try {
   const response = await fetch(url, {cache: 'no-store', signal: controller.signal})
   if (!response.ok) throw new Error(url)
   const result = await response.json()
   if (!Array.isArray(result.cards) || !result.cards.length) throw new Error(url)
   return result
  } finally { clearTimeout(timer) }
 }
 try {
  const [data, ext] = await Promise.all([read('/holdings.json').then(data => {
   if (!cached) onPreview?.({data})
   return data
  }), read('/institution-data.json').catch(() => null)])
  if (!ext) {
   if (cached) return {...cached, stale: true}
   return {data, ext: null}
  }
  const snapshot = {month, data, ext}
  try { localStorage.setItem(key, JSON.stringify(snapshot)) } catch {}
  return snapshot
 } catch (error) {
  if (cached) return {...cached, stale: true}
  throw error
 }
}
