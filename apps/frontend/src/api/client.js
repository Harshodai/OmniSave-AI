const API_BASE = '/api/v1'

export async function fetchPosts({ label, sort, order } = {}) {
  const params = new URLSearchParams()
  if (label) params.set('label', label)
  if (sort) params.set('sort', sort)
  if (order) params.set('order', order)

  const url = `${API_BASE}/posts${params.toString() ? '?' + params.toString() : ''}`

  try {
    const res = await fetch(url)
    if (!res.ok) throw new Error('Failed to fetch posts')
    return await res.json()
  } catch (err) {
    console.error('API Error:', err)
    // Fallback: load from local JSON if API not available
    // Fallback: load from local JSON if API not available
    const localRes = await fetch('/optimized_saved_posts.json')
    if (localRes.ok) {
      return await localRes.json()
    }
    return { posts: [] }
  }
}

export async function fetchLabels() {
  try {
    const res = await fetch(`${API_BASE}/labels`)
    if (!res.ok) throw new Error('Failed to fetch labels')
    return await res.json()
  } catch (err) {
    console.error('API Error:', err)
    return { labels: [] }
  }
}

export async function syncPosts() {
  const res = await fetch(`${API_BASE}/posts/sync`, { method: 'POST' })
  if (!res.ok) throw new Error('Sync failed')
  return await res.json()
}

export async function archivePost(postId) {
  const res = await fetch(`${API_BASE}/posts/${encodeURIComponent(postId)}/archive`, {
    method: 'POST'
  })
  if (!res.ok) throw new Error('Archive failed')
  return await res.json()
}

export async function deletePost(postId) {
  const res = await fetch(`${API_BASE}/posts/${encodeURIComponent(postId)}`, {
    method: 'DELETE'
  })
  if (!res.ok) throw new Error('Delete failed')
  return await res.json()
}
