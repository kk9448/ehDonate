// Both holdings pages use the same snapshot for each Beijing calendar month.
async function holdingsSnapshot(force = false) {
 const key = 'ehDonate.holdings.v1'
 const month = new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 7)
 let cached
 try {
  const saved = JSON.parse(localStorage.getItem(key))
  if (Array.isArray(saved?.data?.cards) && saved.data.cards.length && Array.isArray(saved.ext?.cards)) cached = saved
 } catch {}
 if (!force && cached?.month === month) return cached
 const read = async url => {
  const response = await fetch(url, {cache: 'no-store'})
  if (!response.ok) throw new Error(url)
  const result = await response.json()
  if (!Array.isArray(result.cards) || !result.cards.length) throw new Error(url)
  return result
 }
 try {
  const [data, ext] = await Promise.all([read('/holdings.json'), read('/institution-data.json').catch(() => null)])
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
