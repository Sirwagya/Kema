import { useLocation, useNavigate } from 'react-router-dom'
import { useChat } from '../context/ChatContext'

// Circular icon-only New chat button pinned to the top right of the screen.
export function NewChatButton() {
  const { startNewChat } = useChat()
  const navigate = useNavigate()
  const location = useLocation()

  const handleNewChat = () => {
    startNewChat()
    if (location.pathname !== '/') {
      navigate('/')
    }
  }

  return (
    <button
      type="button"
      className="new-chat-icon"
      aria-label="New chat"
      title="New chat"
      onClick={handleNewChat}
    >
      <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path
          d="M8 3v10M3 8h10"
          stroke="currentColor"
          strokeWidth="1.8"
          strokeLinecap="round"
        />
      </svg>
    </button>
  )
}
