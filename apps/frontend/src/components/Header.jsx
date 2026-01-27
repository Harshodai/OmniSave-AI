import { useState } from 'react'

function Header({ postCount, totalCount, onSync, searchQuery, onSearchChange, sortBy, setSortBy, sortOrder, setSortOrder, viewTitle = 'Explore' }) {
  const [showSortMenu, setShowSortMenu] = useState(false)

  return (
    <header className="header">
      <div className="header-title">
        <h1>{viewTitle}</h1>
        <span className="header-count">{totalCount || postCount}</span>
        <button className="icon-btn sync-btn" onClick={onSync} title="Sync with LinkedIn">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M23 4v6h-6M1 20v-6h6" />
            <path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15" />
          </svg>
        </button>
      </div>

      <div className="header-actions">
        <div className="search-container">
          <svg className="search-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="11" cy="11" r="8" />
            <line x1="21" y1="21" x2="16.65" y2="16.65" />
          </svg>
          <input
            type="text"
            className="search-input"
            placeholder="Search..."
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
          />
        </div>

        <div className="header-icons">
          <div className="dropdown">
            <button
              className="icon-btn"
              onClick={() => setShowSortMenu(!showSortMenu)}
              title="Sort & Filter"
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="4" y1="21" x2="4" y2="14" />
                <line x1="4" y1="10" x2="4" y2="3" />
                <line x1="12" y1="21" x2="12" y2="12" />
                <line x1="12" y1="8" x2="12" y2="3" />
                <line x1="20" y1="21" x2="20" y2="16" />
                <line x1="20" y1="12" x2="20" y2="3" />
                <line x1="1" y1="14" x2="7" y2="14" />
                <line x1="9" y1="8" x2="15" y2="8" />
                <line x1="17" y1="16" x2="23" y2="16" />
              </svg>
            </button>
            {showSortMenu && (
              <div className="dropdown-menu">
                <div className="dropdown-section">SORT BY</div>
                <div
                  className={`dropdown-item ${sortBy === 'date_imported' ? 'active' : ''}`}
                  onClick={() => { setSortBy('date_imported'); setShowSortMenu(false) }}
                >
                  Date Imported {sortBy === 'date_imported' && '✓'}
                </div>
                <div
                  className={`dropdown-item ${sortBy === 'date_posted' ? 'active' : ''}`}
                  onClick={() => { setSortBy('date_posted'); setShowSortMenu(false) }}
                >
                  Date Posted {sortBy === 'date_posted' && '✓'}
                </div>

                <div className="dropdown-divider" />
                <div className="dropdown-section">ORDER</div>
                <div
                  className={`dropdown-item ${sortOrder === 'desc' ? 'active' : ''}`}
                  onClick={() => { setSortOrder('desc'); setShowSortMenu(false) }}
                >
                  Recent → Old {sortOrder === 'desc' && '✓'}
                </div>
                <div
                  className={`dropdown-item ${sortOrder === 'asc' ? 'active' : ''}`}
                  onClick={() => { setSortOrder('asc'); setShowSortMenu(false) }}
                >
                  Old → Recent {sortOrder === 'asc' && '✓'}
                </div>
              </div>
            )}
          </div>

          <button className="icon-btn" title="More options">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <circle cx="12" cy="12" r="1" />
              <circle cx="19" cy="12" r="1" />
              <circle cx="5" cy="12" r="1" />
            </svg>
          </button>
        </div>
      </div>
    </header>
  )
}

export default Header
