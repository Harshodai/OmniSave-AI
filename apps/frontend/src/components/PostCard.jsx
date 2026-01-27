import { useState } from 'react'
import { format } from 'date-fns'

function PostCard({ post, onArchive, isArchived = false }) {
    const [expanded, setExpanded] = useState(false)
    const MAX_LENGTH = 280 // Show less initially, with see more

    const content = post.content || post.content_snippet || ''
    const showSeeMore = content.length > MAX_LENGTH && !expanded
    const displayContent = expanded || content.length <= MAX_LENGTH
        ? content
        : content.slice(0, MAX_LENGTH)

    const handleOpenInLinkedIn = (e) => {
        e.stopPropagation()
        window.open(post.url, '_blank')
    }

    const handleArchive = (e) => {
        e.stopPropagation()
        if (onArchive) {
            onArchive(post.id)
        }
    }

    // Format date like "Jan 26 2026"
    const formatPostDate = (dateStr) => {
        try {
            return format(new Date(dateStr), 'MMM d yyyy')
        } catch {
            return 'Recently'
        }
    }

    // Extract author name from title if not available
    const authorName = post.author || (post.title ? post.title.split('|').pop()?.trim() : 'LinkedIn Member')

    return (
        <article className={`post-card ${isArchived ? 'archived' : ''}`}>
            {/* Header: Avatar + Info + Actions */}
            <header className="post-header">
                <img
                    src={post.author_avatar || `https://ui-avatars.com/api/?name=${encodeURIComponent(authorName?.charAt(0) || 'U')}&background=5a67d8&color=fff&size=56&bold=true`}
                    alt={authorName}
                    className="post-avatar"
                    onError={(e) => e.target.src = 'https://ui-avatars.com/api/?name=U&background=5a67d8&color=fff&size=56'}
                />
                <div className="post-author-info">
                    <span className="post-author-name">{authorName}</span>
                    <span className="post-author-meta">
                        {post.author_subtitle || 'LinkedIn User'} • {formatPostDate(post.extracted_at)}
                    </span>
                </div>

                {/* Action Icons - Top Right */}
                <div className="post-actions">
                    <button className="action-icon" title="Add Label" onClick={(e) => e.stopPropagation()}>
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                            <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z" />
                            <line x1="7" y1="7" x2="7.01" y2="7" />
                        </svg>
                    </button>
                    <button
                        className={`action-icon ${isArchived ? 'active' : ''}`}
                        title={isArchived ? "Unarchive" : "Archive"}
                        onClick={handleArchive}
                    >
                        {/* Archive Box Icon */}
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                            <polyline points="21 8 21 21 3 21 3 8"></polyline>
                            <rect x="1" y="3" width="22" height="5"></rect>
                            <line x1="10" y1="12" x2="14" y2="12"></line>
                        </svg>
                    </button>
                    <button className="action-icon" title="Delete" onClick={(e) => e.stopPropagation()}>
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5">
                            <polyline points="3 6 5 6 21 6" />
                            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                        </svg>
                    </button>
                    <button className="action-icon linkedin" title="View on LinkedIn" onClick={handleOpenInLinkedIn}>
                        <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor">
                            <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z" />
                        </svg>
                    </button>
                </div>
            </header>

            {/* Title/Headline - Bold, separate row */}
            {post.title && (
                <h2 className="post-title">{post.title.split('|')[0].trim()}</h2>
            )}

            {/* Content Body */}
            <div className="post-content">
                <p className="post-text">
                    {displayContent}
                    {showSeeMore && (
                        <>
                            <span className="ellipsis">...</span>
                            <button className="see-more" onClick={() => setExpanded(true)}>
                                see more
                            </button>
                        </>
                    )}
                </p>
                {expanded && content.length > MAX_LENGTH && (
                    <button className="see-less" onClick={() => setExpanded(false)}>
                        show less
                    </button>
                )}
            </div>

            {/* Embedded Image */}
            {post.image_url && (
                <div className="post-image-container">
                    <img
                        src={post.image_url}
                        alt="Post attachment"
                        className="post-image"
                        loading="lazy"
                        onError={(e) => e.target.style.display = 'none'}
                    />
                </div>
            )}

            {/* AI Labels */}
            {post.ai_labels && post.ai_labels.length > 0 && (
                <div className="post-tags">
                    {post.ai_labels.map(label => (
                        <span key={label} className="tag">{label}</span>
                    ))}
                </div>
            )}
        </article>
    )
}

export default PostCard
