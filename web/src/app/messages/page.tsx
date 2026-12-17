'use client';

import { Suspense, useState, useEffect, useRef, FormEvent } from 'react';
import { useRouter, useSearchParams } from 'next/navigation';
import Link from 'next/link';
import { messagesAPI, usersAPI, getAccessToken } from '@/lib/api';
import wsClient from '@/lib/websocket';

interface Conversation {
  id: string;
  type: string;
  name?: string;
  members: { user_id: string; username: string; display_name?: string; avatar_url?: string; role: string }[];
  last_message?: { content?: string; sender_username?: string; created_at: string; message_type: string };
  unread_count: number;
  updated_at: string;
}

interface Message {
  id: string;
  conversation_id: string;
  sender_id?: string;
  sender_username?: string;
  sender_avatar?: string;
  content?: string;
  message_type: string;
  file_url?: string;
  file_name?: string;
  is_edited: boolean;
  is_deleted: boolean;
  reactions: { id: string; user_id: string; username: string; emoji: string }[];
  created_at: string;
}

function MessagesContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [newMessage, setNewMessage] = useState('');
  const [loading, setLoading] = useState(true);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [typingUsers, setTypingUsers] = useState<Set<string>>(new Set());
  const [wsConnected, setWsConnected] = useState(false);
  const [showMobileList, setShowMobileList] = useState(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const typingTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const currentUserId = useRef<string>('');

  useEffect(() => {
    const user = JSON.parse(localStorage.getItem('ht_user') || '{}');
    if (!user.id) { router.push('/login'); return; }
    currentUserId.current = user.id;

    loadConversations();
    connectWebSocket();

    // Auto-open DM if ?user= query param
    const targetUserId = searchParams.get('user');
    if (targetUserId) {
      openDirectConversation(targetUserId);
    }

    return () => {
      wsClient.off('message', handleWsMessage);
      wsClient.off('typing', handleWsTyping);
      wsClient.off('read_receipt', handleWsReadReceipt);
      wsClient.off('connection', handleWsConnection);
    };
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const connectWebSocket = () => {
    const token = getAccessToken();
    if (!token) return;

    wsClient.on('message', handleWsMessage);
    wsClient.on('typing', handleWsTyping);
    wsClient.on('read_receipt', handleWsReadReceipt);
    wsClient.on('connection', handleWsConnection);
    wsClient.connect(token);
  };

  const handleWsConnection = (data: any) => {
    setWsConnected(data.status === 'connected');
  };

  const handleWsMessage = (data: any) => {
    const msg: Message = {
      id: data.message_id,
      conversation_id: data.conversation_id,
      sender_id: data.sender_id,
      sender_username: data.sender_username,
      sender_avatar: data.sender_avatar,
      content: data.content,
      message_type: data.message_type || 'text',
      file_url: data.file_url,
      file_name: data.file_name,
      is_edited: false,
      is_deleted: false,
      reactions: [],
      created_at: data.created_at,
    };

    // Add to current messages if in active conversation
    if (data.conversation_id === activeConvId) {
      setMessages(prev => [...prev, msg]);
      wsClient.sendReadReceipt(data.conversation_id);
    }

    // Update conversation list
    setConversations(prev => {
      const updated = prev.map(c =>
        c.id === data.conversation_id
          ? { ...c, last_message: { content: data.content, sender_username: data.sender_username, created_at: data.created_at, message_type: data.message_type }, unread_count: data.conversation_id === activeConvId ? 0 : c.unread_count + 1, updated_at: data.created_at }
          : c
      );
      return updated.sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime());
    });
  };

  const handleWsTyping = (data: any) => {
    if (data.conversation_id !== activeConvId) return;
    setTypingUsers(prev => {
      const next = new Set(prev);
      if (data.is_typing) next.add(data.user_id);
      else next.delete(data.user_id);
      return next;
    });
    // Auto-clear after 3s
    setTimeout(() => {
      setTypingUsers(prev => { const n = new Set(prev); n.delete(data.user_id); return n; });
    }, 3000);
  };

  const handleWsReadReceipt = (_data: any) => { /* future: update message read status UI */ };

  const loadConversations = async () => {
    try {
      const { data } = await messagesAPI.listConversations();
      setConversations(data.conversations);
    } catch (err) {
      console.error('Failed to load conversations:', err);
    } finally {
      setLoading(false);
    }
  };

  const openDirectConversation = async (userId: string) => {
    try {
      const { data } = await messagesAPI.createDirect(userId);
      setActiveConvId(data.id);
      setShowMobileList(false);
      loadMessages(data.id);
      loadConversations();
    } catch (err) {
      console.error('Failed to create conversation:', err);
    }
  };

  const loadMessages = async (convId: string) => {
    setMessagesLoading(true);
    try {
      const { data } = await messagesAPI.getMessages(convId);
      setMessages(data.messages.reverse()); // API returns newest first, we want oldest first
      wsClient.sendReadReceipt(convId);
    } catch (err) {
      console.error('Failed to load messages:', err);
    } finally {
      setMessagesLoading(false);
    }
  };

  const selectConversation = (conv: Conversation) => {
    setActiveConvId(conv.id);
    setShowMobileList(false);
    loadMessages(conv.id);
    // Clear unread
    setConversations(prev => prev.map(c => c.id === conv.id ? { ...c, unread_count: 0 } : c));
  };

  const handleSend = (e: FormEvent) => {
    e.preventDefault();
    if (!newMessage.trim() || !activeConvId) return;

    if (wsClient.isConnected) {
      wsClient.sendMessage(activeConvId, newMessage.trim());
    } else {
      // Fallback to REST
      messagesAPI.sendMessage(activeConvId, { content: newMessage.trim(), message_type: 'text' })
        .then(({ data }) => setMessages(prev => [...prev, data]))
        .catch(err => console.error('Send failed:', err));
    }

    setNewMessage('');
  };

  const handleTyping = () => {
    if (!activeConvId) return;
    wsClient.sendTyping(activeConvId, true);
    if (typingTimeoutRef.current) clearTimeout(typingTimeoutRef.current);
    typingTimeoutRef.current = setTimeout(() => {
      wsClient.sendTyping(activeConvId!, false);
    }, 2000);
  };

  const getConversationName = (conv: Conversation) => {
    if (conv.name) return conv.name;
    const other = conv.members.find(m => m.user_id !== currentUserId.current);
    return other?.display_name || other?.username || 'Unknown';
  };

  const getConversationAvatar = (conv: Conversation) => {
    if (conv.type === 'group') return '👥';
    const other = conv.members.find(m => m.user_id !== currentUserId.current);
    return other?.display_name?.[0]?.toUpperCase() || other?.username?.[0]?.toUpperCase() || '?';
  };

  const formatTime = (dateStr: string) => {
    const d = new Date(dateStr);
    const now = new Date();
    const diffMs = now.getTime() - d.getTime();
    if (diffMs < 86400000) return d.toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' });
    if (diffMs < 604800000) return d.toLocaleDateString('en-US', { weekday: 'short' });
    return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
  };

  const activeConv = conversations.find(c => c.id === activeConvId);

  return (
    <div style={{ height: '100vh', background: 'var(--color-bg-primary)', display: 'flex', flexDirection: 'column' }}>
      {/* Top Nav */}
      <nav style={{
        height: '56px', flexShrink: 0,
        background: 'rgba(6, 10, 26, 0.85)', backdropFilter: 'blur(16px)',
        borderBottom: '1px solid var(--glass-border)',
        display: 'flex', alignItems: 'center', padding: '0 1rem', gap: '0.75rem',
      }}>
        {activeConvId && !showMobileList ? (
          <>
            <button onClick={() => { setShowMobileList(true); setActiveConvId(null); }} className="btn btn-ghost btn-icon hide-desktop" style={{ fontSize: '1.25rem' }}>←</button>
            <button onClick={() => router.push('/feed')} className="btn btn-ghost btn-icon hide-mobile" style={{ fontSize: '1.25rem' }}>←</button>
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: '700', fontSize: '0.9375rem' }}>{activeConv ? getConversationName(activeConv) : 'Chat'}</div>
              <div style={{ fontSize: '0.6875rem', color: typingUsers.size > 0 ? 'var(--color-accent-emerald)' : 'var(--color-text-muted)' }}>
                {typingUsers.size > 0 ? 'typing...' : (wsConnected ? 'online' : 'connecting...')}
              </div>
            </div>
          </>
        ) : (
          <>
            <Link href="/feed" className="btn btn-ghost btn-icon" style={{ fontSize: '1.25rem' }}>←</Link>
            <h1 style={{ fontSize: '1.125rem', fontWeight: '700', flex: 1 }}>Messages</h1>
            <div style={{ width: '8px', height: '8px', borderRadius: '50%', background: wsConnected ? 'var(--color-accent-emerald)' : 'var(--color-accent-red)' }} />
          </>
        )}
      </nav>

      {/* Main Content */}
      <div style={{ flex: 1, display: 'flex', overflow: 'hidden' }}>
        {/* Conversation List */}
        <div style={{
          width: '340px', borderRight: '1px solid var(--glass-border)',
          overflowY: 'auto', flexShrink: 0,
          display: (!activeConvId || showMobileList) ? 'block' : undefined,
        }}
        className={activeConvId && !showMobileList ? 'hide-mobile' : ''}
        >
          {loading ? (
            <div style={{ padding: '1rem' }}>
              {[1, 2, 3, 4, 5].map(i => (
                <div key={i} style={{ display: 'flex', gap: '0.75rem', padding: '0.75rem 0', alignItems: 'center' }}>
                  <div className="skeleton" style={{ width: '48px', height: '48px', borderRadius: '50%', flexShrink: 0 }} />
                  <div style={{ flex: 1 }}>
                    <div className="skeleton" style={{ width: '120px', height: '14px', marginBottom: '6px' }} />
                    <div className="skeleton" style={{ width: '180px', height: '12px' }} />
                  </div>
                </div>
              ))}
            </div>
          ) : conversations.length === 0 ? (
            <div style={{ padding: '3rem 1.5rem', textAlign: 'center' }}>
              <div style={{ fontSize: '3rem', marginBottom: '1rem' }}>💬</div>
              <h3 style={{ fontSize: '1rem', fontWeight: '700', marginBottom: '0.5rem' }}>No conversations</h3>
              <p style={{ fontSize: '0.8125rem', color: 'var(--color-text-secondary)' }}>Visit a profile and tap &quot;Message&quot; to start chatting</p>
            </div>
          ) : (
            <div>
              {conversations.map(conv => (
                <button
                  key={conv.id}
                  onClick={() => selectConversation(conv)}
                  style={{
                    width: '100%', display: 'flex', gap: '0.75rem', padding: '0.875rem 1rem',
                    alignItems: 'center', background: conv.id === activeConvId ? 'rgba(59,130,246,0.08)' : 'transparent',
                    border: 'none', borderBottom: '1px solid var(--glass-border)',
                    cursor: 'pointer', textAlign: 'left', color: 'var(--color-text-primary)',
                    transition: 'background var(--transition-fast)',
                    fontFamily: 'var(--font-family)',
                  }}
                  onMouseEnter={e => { if (conv.id !== activeConvId) (e.currentTarget.style.background = 'rgba(148,163,184,0.05)'); }}
                  onMouseLeave={e => { if (conv.id !== activeConvId) (e.currentTarget.style.background = 'transparent'); }}
                >
                  <div style={{
                    width: '48px', height: '48px', borderRadius: '50%', flexShrink: 0,
                    background: 'var(--gradient-secondary)', display: 'flex',
                    alignItems: 'center', justifyContent: 'center',
                    fontSize: '1.125rem', fontWeight: '700', color: 'white',
                  }}>
                    {getConversationAvatar(conv)}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '2px' }}>
                      <span style={{ fontWeight: '600', fontSize: '0.9375rem', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {getConversationName(conv)}
                      </span>
                      {conv.last_message && (
                        <span style={{ fontSize: '0.6875rem', color: 'var(--color-text-muted)', flexShrink: 0, marginLeft: '0.5rem' }}>
                          {formatTime(conv.last_message.created_at)}
                        </span>
                      )}
                    </div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{
                        fontSize: '0.8125rem', color: 'var(--color-text-muted)',
                        overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                      }}>
                        {conv.last_message ? (conv.last_message.message_type !== 'text' ? `📎 ${conv.last_message.message_type}` : conv.last_message.content) : 'No messages yet'}
                      </span>
                      {conv.unread_count > 0 && (
                        <span style={{
                          width: '20px', height: '20px', borderRadius: '50%',
                          background: 'var(--color-accent-blue)', color: 'white',
                          fontSize: '0.625rem', fontWeight: '700',
                          display: 'flex', alignItems: 'center', justifyContent: 'center',
                          flexShrink: 0, marginLeft: '0.5rem',
                        }}>
                          {conv.unread_count > 9 ? '9+' : conv.unread_count}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Chat Area */}
        <div style={{
          flex: 1, display: 'flex', flexDirection: 'column',
        }}
        className={!activeConvId && showMobileList ? 'hide-mobile' : ''}
        >
          {!activeConvId ? (
            <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', gap: '1rem' }}>
              <div style={{ fontSize: '4rem' }}>💬</div>
              <h2 style={{ fontSize: '1.25rem', fontWeight: '700' }}>Select a conversation</h2>
              <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>Choose from your conversations or start a new one</p>
            </div>
          ) : (
            <>
              {/* Messages */}
              <div style={{ flex: 1, overflowY: 'auto', padding: '1rem', display: 'flex', flexDirection: 'column', gap: '0.375rem' }}>
                {messagesLoading ? (
                  <div style={{ display: 'flex', justifyContent: 'center', padding: '2rem' }}>
                    <div className="animate-pulse" style={{ color: 'var(--color-text-muted)' }}>Loading messages...</div>
                  </div>
                ) : messages.length === 0 ? (
                  <div style={{ display: 'flex', justifyContent: 'center', padding: '3rem', flexDirection: 'column', alignItems: 'center', gap: '0.5rem' }}>
                    <div style={{ fontSize: '2.5rem' }}>👋</div>
                    <p style={{ color: 'var(--color-text-secondary)', fontSize: '0.875rem' }}>Start the conversation!</p>
                  </div>
                ) : (
                  messages.map(msg => {
                    const isOwn = msg.sender_id === currentUserId.current;
                    return (
                      <div key={msg.id} style={{
                        display: 'flex', justifyContent: isOwn ? 'flex-end' : 'flex-start',
                        animation: 'fadeIn 0.2s ease-out',
                      }}>
                        <div style={{
                          maxWidth: '70%', padding: '0.625rem 0.875rem',
                          borderRadius: isOwn ? '1rem 1rem 0.25rem 1rem' : '1rem 1rem 1rem 0.25rem',
                          background: isOwn ? 'var(--gradient-primary)' : 'var(--color-bg-tertiary)',
                          color: isOwn ? 'white' : 'var(--color-text-primary)',
                        }}>
                          {!isOwn && (
                            <div style={{ fontSize: '0.6875rem', fontWeight: '600', color: 'var(--color-accent-blue)', marginBottom: '2px' }}>
                              {msg.sender_username}
                            </div>
                          )}
                          {msg.is_deleted ? (
                            <span style={{ fontStyle: 'italic', opacity: 0.6, fontSize: '0.8125rem' }}>Message deleted</span>
                          ) : (
                            <>
                              {msg.content && <p style={{ fontSize: '0.875rem', lineHeight: '1.5', margin: 0, wordBreak: 'break-word' }}>{msg.content}</p>}
                              {msg.file_url && (
                                <a href={msg.file_url} target="_blank" rel="noopener noreferrer"
                                  style={{ fontSize: '0.8125rem', color: isOwn ? 'rgba(255,255,255,0.85)' : 'var(--color-accent-blue)', display: 'block', marginTop: '4px' }}>
                                  📎 {msg.file_name || 'Attachment'}
                                </a>
                              )}
                            </>
                          )}
                          <div style={{ fontSize: '0.625rem', opacity: 0.6, marginTop: '4px', textAlign: 'right' }}>
                            {formatTime(msg.created_at)}
                            {msg.is_edited && ' · edited'}
                          </div>
                          {msg.reactions.length > 0 && (
                            <div style={{ display: 'flex', gap: '4px', marginTop: '4px', flexWrap: 'wrap' }}>
                              {msg.reactions.map(r => (
                                <span key={r.id} style={{ fontSize: '0.75rem', background: 'rgba(0,0,0,0.2)', borderRadius: '999px', padding: '1px 6px' }}>
                                  {r.emoji}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
                {typingUsers.size > 0 && (
                  <div style={{ fontSize: '0.75rem', color: 'var(--color-accent-emerald)', paddingLeft: '0.5rem', animation: 'pulse 1.5s infinite' }}>
                    Someone is typing...
                  </div>
                )}
                <div ref={messagesEndRef} />
              </div>

              {/* Message Input */}
              <form onSubmit={handleSend} style={{
                padding: '0.75rem 1rem', borderTop: '1px solid var(--glass-border)',
                display: 'flex', gap: '0.5rem', alignItems: 'flex-end',
                background: 'rgba(6, 10, 26, 0.6)',
              }}>
                <button type="button" className="btn btn-ghost btn-icon" style={{ flexShrink: 0, fontSize: '1.125rem' }}>📎</button>
                <input
                  className="input"
                  placeholder="Type a message..."
                  value={newMessage}
                  onChange={e => { setNewMessage(e.target.value); handleTyping(); }}
                  style={{ flex: 1, background: 'var(--color-bg-tertiary)', borderColor: 'transparent' }}
                  autoComplete="off"
                />
                <button type="submit" className="btn btn-primary btn-icon" disabled={!newMessage.trim()} style={{ flexShrink: 0, fontSize: '1rem' }}>
                  ➤
                </button>
              </form>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export default function MessagesPage() {
  return (
    <Suspense fallback={<div style={{ minHeight: '100vh', background: 'var(--color-bg-primary)' }} />}>
      <MessagesContent />
    </Suspense>
  );
}
