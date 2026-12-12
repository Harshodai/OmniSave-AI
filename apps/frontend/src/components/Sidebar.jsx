import { useState } from 'react'

function Sidebar({
  activeLabel,
  onLabelSelect,
  activeView = 'all',
  onViewChange,
  allCount = 0,
  archivedCount = 0,
  labels = []
}) {
  const [labelsExpanded, setLabelsExpanded] = useState(true)
  const [curationExpanded, setCurationExpanded] = useState(true)
  const [consumptionExpanded, setConsumptionExpanded] = useState(false)

  const handleViewClick = (view) => {
    if (onViewChange) {
      onViewChange(view)
    }
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-logo">
        <span className="logo-icon">📚</span>
        <span className="logo-text">OmniSave AI</span>
      </div>

      {/* Curation Section */}
      <div className="sidebar-section">
        <div
          className="sidebar-section-title collapsible"
          onClick={() => setCurationExpanded(!curationExpanded)}
        >
          <span className="chevron">{curationExpanded ? '▼' : '▶'}</span>
          <span>Library</span>
        </div>

        {curationExpanded && (
          <>
            <div
              className={`sidebar-item ${activeView === 'all' && !activeLabel ? 'active' : ''}`}
              onClick={() => { handleViewClick('all'); onLabelSelect(null); }}
            >
              <span className="sidebar-item-icon">📑</span>
              <span className="sidebar-item-text">All Bookmarks</span>
              <span className="sidebar-item-count">{allCount}</span>
            </div>

            {/* Labels Sub-section */}
            <div
              className="sidebar-item"
              onClick={() => setLabelsExpanded(!labelsExpanded)}
            >
              <span className="sidebar-item-icon">🏷️</span>
              <span className="sidebar-item-text">Labels</span>
              <span className="sidebar-item-count">{labels.length}</span>
              <span className="expand-icon">{labelsExpanded ? '−' : '+'}</span>
            </div>

            {labelsExpanded && labels.length > 0 && (
              <div className="sidebar-labels-list">
                {labels.slice(0, 15).map(label => (
                  <div
                    key={label}
                    className={`sidebar-item sidebar-label ${activeLabel === label ? 'active' : ''}`}
                    onClick={() => { handleViewClick('all'); onLabelSelect(label); }}
                  >
                    <span className="label-dot"></span>
                    <span className="sidebar-item-text">{label}</span>
                  </div>
                ))}
                {labels.length > 15 && (
                  <div className="sidebar-item sidebar-label muted">
                    +{labels.length - 15} more...
                  </div>
                )}
              </div>
            )}

            <div
              className={`sidebar-item ${activeView === 'archived' ? 'active' : ''}`}
              onClick={() => handleViewClick('archived')}
            >
              <span className="sidebar-item-icon">📦</span>
              <span className="sidebar-item-text">Archive</span>
              {archivedCount > 0 && (
                <span className="sidebar-item-count">{archivedCount}</span>
              )}
            </div>
          </>
        )}
      </div>

      {/* Consumption Section */}
      <div className="sidebar-section">
        <div
          className="sidebar-section-title collapsible"
          onClick={() => setConsumptionExpanded(!consumptionExpanded)}
        >
          <span className="chevron">{consumptionExpanded ? '▼' : '▶'}</span>
          <span>Tools</span>
        </div>

        {consumptionExpanded && (
          <>
            <div
              className={`sidebar-item ${activeLabel === 'processing' ? 'active' : ''}`}
              onClick={async () => {
                if (confirm('Start AI auto-labeling for all posts? This runs in the background.')) {
                  try {
                    await fetch('http://localhost:3000/api/v1/posts/process', { method: 'POST' })
                    alert('AI Labeling started! Check back in a few minutes.')
                  } catch (e) {
                    alert('Failed to start AI labeling')
                    console.error(e)
                  }
                }
              }}
            >
              <span className="sidebar-item-icon">✨</span>
              <span className="sidebar-item-text">Auto-Label (AI)</span>
              <span className="sidebar-badge">Beta</span>
            </div>

            <div
              className="sidebar-item"
              onClick={async () => {
                if (confirm('Fetch full content for truncated posts? This iterates slowly to avoid detection.')) {
                  try {
                    await fetch('http://localhost:3000/api/v1/posts/fetch-content', { method: 'POST' })
                    alert('Content fetching started! This will take a while.')
                  } catch (e) {
                    alert('Failed to start fetching')
                    console.error(e)
                  }
                }
              }}
            >
              <span className="sidebar-item-icon">📥</span>
              <span className="sidebar-item-text">Fetch Content</span>
            </div>

            <div
              className="sidebar-item"
              onClick={async () => {
                if (confirm('New posts come from the OmniSave Chrome extension and ./omnisave import. Start a sync anyway?')) {
                  try {
                    await fetch('http://localhost:3000/api/v1/posts/sync', { method: 'POST' })
                    alert('Sync job started! New posts will appear shortly.')
                  } catch (e) {
                    alert('Failed to start sync')
                    console.error(e)
                  }
                }
              }}
            >
              <span className="sidebar-item-icon">🔄</span>
              <span className="sidebar-item-text">Sync (Import)</span>
            </div>

            <div
              className="sidebar-item"
              onClick={() => {
                window.open('http://localhost:3000/api/v1/posts/export', '_blank')
              }}
            >
              <span className="sidebar-item-icon">📤</span>
              <span className="sidebar-item-text">Export Data</span>
            </div>

            <div className="sidebar-item">
              <span className="sidebar-item-icon">🎯</span>
              <span className="sidebar-item-text">Smart Views</span>
              <span className="sidebar-badge">Soon</span>
            </div>
          </>
        )}
      </div>

      {/* Footer */}
      <div className="sidebar-footer">
        <div className="sidebar-item">
          <span className="sidebar-item-icon">⚙️</span>
          <span className="sidebar-item-text">Settings</span>
        </div>
      </div>
    </aside>
  )
}

export default Sidebar
