import './Skeleton.css'

function PostCardSkeleton() {
    return (
        <article className="post-card skeleton-card">
            {/* Header Skeleton */}
            <div className="post-header">
                <div className="skeleton skeleton-avatar"></div>
                <div className="post-author-info">
                    <div className="skeleton skeleton-text skeleton-name"></div>
                    <div className="skeleton skeleton-text skeleton-subtitle"></div>
                    <div className="skeleton skeleton-text skeleton-meta"></div>
                </div>
            </div>

            {/* Content Skeleton */}
            <div className="post-body">
                <div className="skeleton skeleton-text skeleton-line"></div>
                <div className="skeleton skeleton-text skeleton-line"></div>
                <div className="skeleton skeleton-text skeleton-line-short"></div>
            </div>

            {/* Action Bar Skeleton */}
            <div className="post-actions">
                <div className="skeleton skeleton-btn"></div>
                <div className="skeleton skeleton-btn"></div>
                <div className="skeleton skeleton-btn"></div>
                <div className="skeleton skeleton-btn"></div>
            </div>
        </article>
    )
}

export default PostCardSkeleton
