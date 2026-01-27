import { useState, useEffect, useRef, useCallback } from 'react'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import PostCard from './components/PostCard'
import PostCardSkeleton from './components/PostCardSkeleton'

function App() {
    const [posts, setPosts] = useState([])
    const [displayPosts, setDisplayPosts] = useState([])
    const [archivedIds, setArchivedIds] = useState(new Set())
    const [loading, setLoading] = useState(true)
    const [loadingMore, setLoadingMore] = useState(false)
    const [searchQuery, setSearchQuery] = useState('')
    const [activeLabel, setActiveLabel] = useState(null)
    const [activeView, setActiveView] = useState('all') // 'all' or 'archived'
    const [sortBy, setSortBy] = useState('date_imported')
    const [sortOrder, setSortOrder] = useState('desc')
    const [page, setPage] = useState(1)
    const [hasMore, setHasMore] = useState(true)

    const POSTS_PER_PAGE = 20
    const observerRef = useRef(null)
    const loadMoreRef = useRef(null)

    // Load archived IDs from localStorage
    useEffect(() => {
        const saved = localStorage.getItem('archivedPosts')
        if (saved) {
            setArchivedIds(new Set(JSON.parse(saved)))
        }
    }, [])

    // Save archived IDs to localStorage
    useEffect(() => {
        localStorage.setItem('archivedPosts', JSON.stringify([...archivedIds]))
    }, [archivedIds])

    useEffect(() => {
        loadPosts()
    }, [])

    useEffect(() => {
        setPage(1)
        setHasMore(true)
    }, [searchQuery, activeLabel, sortBy, sortOrder, activeView])

    useEffect(() => {
        applyFilters()
    }, [posts, searchQuery, activeLabel, sortBy, sortOrder, page, activeView, archivedIds])

    // Infinite scroll observer
    useEffect(() => {
        if (loading) return

        const observer = new IntersectionObserver(
            (entries) => {
                if (entries[0].isIntersecting && hasMore && !loadingMore) {
                    loadMore()
                }
            },
            { threshold: 0.1 }
        )

        if (loadMoreRef.current) {
            observer.observe(loadMoreRef.current)
        }

        observerRef.current = observer

        return () => {
            if (observerRef.current) {
                observerRef.current.disconnect()
            }
        }
    }, [loading, hasMore, loadingMore, displayPosts.length])

    const loadPosts = async () => {
        setLoading(true)
        try {
            const res = await fetch('/optimized_saved_posts.json')
            if (res.ok) {
                const json = await res.json()
                const rawPosts = json.posts || []
                const processed = rawPosts.map((p, i) => ({
                    ...p,
                    id: p.urn || `post-${i}`,
                    extracted_at: p.extracted_at || new Date().toISOString()
                }))
                setPosts(processed)
            } else {
                console.error("Failed to load optimized posts")
            }
        } catch (err) {
            console.error('Failed to load posts:', err)
        }
        setLoading(false)
    }

    const applyFilters = () => {
        let filtered = [...posts]

        // 1. View filter (all vs archived)
        if (activeView === 'archived') {
            filtered = filtered.filter(post => archivedIds.has(post.id))
        } else if (activeView === 'all') {
            // Show all non-archived posts
            filtered = filtered.filter(post => !archivedIds.has(post.id))
        }

        // 2. Search
        if (searchQuery) {
            const query = searchQuery.toLowerCase()
            filtered = filtered.filter(post =>
                (post.author || '').toLowerCase().includes(query) ||
                (post.content || post.content_snippet || '').toLowerCase().includes(query) ||
                (post.title || '').toLowerCase().includes(query)
            )
        }

        // 3. Label Filter
        if (activeLabel) {
            filtered = filtered.filter(post =>
                post.labels?.includes(activeLabel) || post.ai_labels?.includes(activeLabel)
            )
        }

        // 4. Sort
        filtered.sort((a, b) => {
            const aDate = new Date(a.extracted_at)
            const bDate = new Date(b.extracted_at)
            return sortOrder === 'desc' ? bDate - aDate : aDate - bDate
        })

        // 5. Pagination
        const paged = filtered.slice(0, page * POSTS_PER_PAGE)
        setDisplayPosts(paged)
        setHasMore(paged.length < filtered.length)
    }

    const loadMore = useCallback(() => {
        if (loadingMore || !hasMore) return
        setLoadingMore(true)
        setTimeout(() => {
            setPage(prev => prev + 1)
            setLoadingMore(false)
        }, 300)
    }, [loadingMore, hasMore])

    const handleArchive = (postId) => {
        setArchivedIds(prev => {
            const next = new Set(prev)
            if (next.has(postId)) {
                next.delete(postId) // Unarchive
            } else {
                next.add(postId) // Archive
            }
            return next
        })
    }

    const handleViewChange = (view) => {
        setActiveView(view)
        setActiveLabel(null) // Reset label filter when changing view
    }

    // Extract all labels from posts
    const allLabels = [...new Set(
        posts.flatMap(p => [...(p.labels || []), ...(p.ai_labels || [])])
    )].filter(Boolean)

    // Count posts
    const allCount = posts.filter(p => !archivedIds.has(p.id)).length
    const archivedCount = archivedIds.size

    // Skeleton loading UI
    const renderSkeletons = () => (
        <div className="posts-feed">
            {[...Array(4)].map((_, i) => (
                <PostCardSkeleton key={`skeleton-${i}`} />
            ))}
        </div>
    )

    return (
        <div className="app">
            <Sidebar
                activeLabel={activeLabel}
                onLabelSelect={setActiveLabel}
                activeView={activeView}
                onViewChange={handleViewChange}
                allCount={allCount}
                archivedCount={archivedCount}
                labels={allLabels}
            />

            <main className="main-content">
                <Header
                    postCount={displayPosts.length}
                    totalCount={activeView === 'archived' ? archivedCount : allCount}
                    onSync={() => window.location.reload()}
                    searchQuery={searchQuery}
                    onSearchChange={setSearchQuery}
                    sortBy={sortBy}
                    setSortBy={setSortBy}
                    sortOrder={sortOrder}
                    setSortOrder={setSortOrder}
                    loading={loading}
                    viewTitle={activeView === 'archived' ? 'Archive' : 'All Bookmarks'}
                />

                {loading ? (
                    renderSkeletons()
                ) : displayPosts.length === 0 ? (
                    <div className="empty-state">
                        <div className="empty-icon">
                            {activeView === 'archived' ? '📦' : '📑'}
                        </div>
                        <h3>{activeView === 'archived' ? 'No archived posts' : 'No posts found'}</h3>
                        <p>{activeView === 'archived'
                            ? 'Archive posts by clicking the archive icon on any post.'
                            : 'Try adjusting your search or filters.'}</p>
                    </div>
                ) : (
                    <div className="posts-feed">
                        {displayPosts.map((post) => (
                            <PostCard
                                key={post.id}
                                post={post}
                                onArchive={handleArchive}
                                isArchived={archivedIds.has(post.id)}
                            />
                        ))}

                        {/* Infinite scroll sentinel */}
                        {hasMore && (
                            <div ref={loadMoreRef} className="infinite-scroll-sentinel">
                                {loadingMore && (
                                    <div className="loading-more">
                                        <div className="loading-spinner-small" />
                                        <span>Loading more posts...</span>
                                    </div>
                                )}
                            </div>
                        )}

                        {!hasMore && displayPosts.length > 0 && (
                            <div className="end-of-feed">
                                <span>✨ You've seen all {displayPosts.length} posts</span>
                            </div>
                        )}
                    </div>
                )}
            </main>
        </div>
    )
}

export default App
