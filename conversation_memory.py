# ==========================================
# CONVERSATION MEMORY - Context Tracking
# ==========================================

from collections import defaultdict
from datetime import datetime
from typing import List, Dict, Any

class ConversationMemory:
    """Stores and retrieves conversation context"""
    
    def __init__(self, max_history: int = 10):
        self.session_memories: Dict[str, List[Dict]] = defaultdict(list)
        self.max_history = max_history
    
    def add_interaction(self, session_id: str, user_message: str, 
                       bot_response: str, intent: str, confidence: float):
        """Store an interaction in memory"""
        self.session_memories[session_id].append({
            'user': user_message,
            'bot': bot_response,
            'intent': intent,
            'confidence': confidence,
            'timestamp': datetime.now()
        })
        
        # Keep only last N interactions
        if len(self.session_memories[session_id]) > self.max_history:
            self.session_memories[session_id] = self.session_memories[session_id][-self.max_history:]
    
    def get_context(self, session_id: str) -> List[Dict]:
        """Get recent conversation context"""
        return self.session_memories.get(session_id, [])
    
    def get_last_intent(self, session_id: str) -> str:
        """Get last detected intent"""
        context = self.get_context(session_id)
        if context:
            return context[-1].get('intent', 'unknown')
        return 'unknown'
    
    def get_last_user_message(self, session_id: str) -> str:
        """Get last user message"""
        context = self.get_context(session_id)
        if context:
            return context[-1].get('user', '')
        return ''
    
    def clear_session(self, session_id: str):
        """Clear session memory"""
        if session_id in self.session_memories:
            del self.session_memories[session_id]