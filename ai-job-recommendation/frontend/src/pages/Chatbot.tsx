import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  Avatar,
  Button,
  Card,
  Col,
  Empty,
  Input,
  Popconfirm,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
} from 'antd'
import {
  BankOutlined,
  DeleteOutlined,
  EnvironmentOutlined,
  ExportOutlined,
  MessageOutlined,
  PlusOutlined,
  RobotOutlined,
  SendOutlined,
  UserOutlined,
} from '@ant-design/icons'
import { api, errorMessage, get, LONG_REQUEST_TIMEOUT_MS } from '../services/api'
import { safeApplicationUrl } from '../components/JobCard'
import type { ChatConversation, ChatMessage, Job } from '../types'

const { Title, Text, Paragraph } = Typography

const QUICK_PROMPTS = [
  'Hi! What can you help me with?',
  'Find full-time Python developer jobs',
  'How can I improve my resume?',
  'What skills should I learn for full-stack roles?',
]

export function Chatbot() {
  const cache = useQueryClient()
  const [activeConvId, setActiveConvId] = useState<string | null>(null)
  const [input, setInput] = useState('')
  const [optimisticUserMsg, setOptimisticUserMsg] = useState<string | null>(null)
  const messagesEndRef = useRef<HTMLDivElement | null>(null)

  const conversationsQuery = useQuery<{ items: ChatConversation[] }>({
    queryKey: ['/chat/conversations'],
    queryFn: () => get<{ items: ChatConversation[] }>('/chat/conversations'),
  })

  const conversationDetailQuery = useQuery<{
    conversation: ChatConversation
    messages: ChatMessage[]
  }>({
    queryKey: ['/chat/conversations', activeConvId],
    queryFn: () => get(`/chat/conversations/${activeConvId}`),
    enabled: !!activeConvId,
  })

  const createConvMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post<ChatConversation>('/chat/conversation', { title: 'New Career Chat' })
      return res.data
    },
    onSuccess: (conv) => {
      setActiveConvId(conv.id)
      cache.invalidateQueries({ queryKey: ['/chat/conversations'] })
    },
    onError: (err) => toast.error(errorMessage(err)),
  })

  const deleteConvMutation = useMutation({
    mutationFn: async (convId: string) => {
      await api.delete(`/chat/conversations/${convId}`)
      return convId
    },
    onSuccess: (deletedId) => {
      if (activeConvId === deletedId) {
        setActiveConvId(null)
      }
      cache.invalidateQueries({ queryKey: ['/chat/conversations'] })
      toast.success('Conversation deleted')
    },
    onError: (err) => toast.error(errorMessage(err)),
  })

  const sendMutation = useMutation({
    mutationFn: async (text: string) => {
      setOptimisticUserMsg(text)
      const res = await api.post<{
        conversation: ChatConversation
        reply: string
        jobs: Partial<Job>[]
      }>('/chat/message', {
        conversation_id: activeConvId,
        message: text,
        use_web_search: false,
      }, { timeout: LONG_REQUEST_TIMEOUT_MS })
      return res.data
    },
    onSuccess: (data) => {
      setOptimisticUserMsg(null)
      setInput('')
      if (!activeConvId && data.conversation?.id) {
        setActiveConvId(data.conversation.id)
      }
      cache.invalidateQueries({ queryKey: ['/chat/conversations'] })
      cache.invalidateQueries({ queryKey: ['/chat/conversations', data.conversation?.id || activeConvId] })
    },
    onError: (err) => {
      setOptimisticUserMsg(null)
      toast.error(errorMessage(err))
    },
  })

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [conversationDetailQuery.data?.messages, optimisticUserMsg, sendMutation.isPending])

  function handleSend(textOverride?: string) {
    const text = (textOverride ?? input).trim()
    if (!text || sendMutation.isPending) return
    if (!textOverride) setInput('')
    sendMutation.mutate(text)
  }

  const messages = conversationDetailQuery.data?.messages || []
  const conversations = conversationsQuery.data?.items || []

  return (
    <div style={{ maxWidth: 1280, margin: '0 auto', padding: '16px 8px 32px' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 20,
          flexWrap: 'wrap',
          gap: 12,
        }}
      >
        <div>
          <Text strong style={{ fontSize: 12, color: '#2563eb', textTransform: 'uppercase', letterSpacing: 1 }}>
            Groq Career Assistant · Full-Time Jobs Only
          </Text>
          <Title level={2} style={{ margin: '4px 0 0', fontWeight: 800, color: '#0f172a' }}>
            AI Career Chatbot
          </Title>
        </div>

        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => {
            setActiveConvId(null)
            createConvMutation.mutate()
          }}
          loading={createConvMutation.isPending}
          style={{ borderRadius: 10, fontWeight: 600 }}
        >
          New Conversation
        </Button>
      </div>

      <Row gutter={[20, 20]}>
        {/* Conversation History Sidebar */}
        <Col xs={24} md={7}>
          <Card
            title={<Text strong>Conversation History</Text>}
            style={{ borderRadius: 16, border: '1px solid #e2e8f0', height: '100%' }}
            styles={{ body: { padding: 12, maxHeight: 580, overflowY: 'auto' } }}
          >
            {conversations.length === 0 ? (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="No conversations yet. Send a message to start."
              />
            ) : (
              <Space direction="vertical" size={8} style={{ width: '100%' }}>
                {conversations.map((conv) => {
                  const isActive = conv.id === activeConvId
                  return (
                    <div
                      key={conv.id}
                      onClick={() => setActiveConvId(conv.id)}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        padding: '10px 12px',
                        borderRadius: 10,
                        cursor: 'pointer',
                        background: isActive ? '#eff6ff' : '#f8fafc',
                        border: `1px solid ${isActive ? '#bfdbfe' : '#e2e8f0'}`,
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0, flex: 1 }}>
                        <MessageOutlined style={{ color: isActive ? '#2563eb' : '#64748b' }} />
                        <Text
                          ellipsis
                          strong={isActive}
                          style={{ fontSize: 13, color: isActive ? '#1d4ed8' : '#334155' }}
                        >
                          {conv.title || 'Career Chat'}
                        </Text>
                      </div>
                      <Popconfirm
                        title="Delete conversation?"
                        onConfirm={(e) => {
                          e?.stopPropagation()
                          deleteConvMutation.mutate(conv.id)
                        }}
                        onCancel={(e) => e?.stopPropagation()}
                      >
                        <Button
                          type="text"
                          size="small"
                          danger
                          icon={<DeleteOutlined />}
                          onClick={(e) => e.stopPropagation()}
                        />
                      </Popconfirm>
                    </div>
                  )
                })}
              </Space>
            )}
          </Card>
        </Col>

        {/* Chat Area */}
        <Col xs={24} md={17}>
          <Card
            style={{
              borderRadius: 16,
              border: '1px solid #e2e8f0',
              display: 'flex',
              flexDirection: 'column',
              minHeight: 620,
            }}
            styles={{
              body: {
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                height: 620,
                padding: 20,
              },
            }}
          >
            {/* Message Thread */}
            <div style={{ flex: 1, overflowY: 'auto', paddingRight: 6, marginBottom: 16 }}>
              {messages.length === 0 && !optimisticUserMsg ? (
                <div style={{ textAlign: 'center', padding: '48px 16px' }}>
                  <Avatar
                    size={56}
                    icon={<RobotOutlined />}
                    style={{ backgroundColor: '#eff6ff', color: '#2563eb', marginBottom: 16 }}
                  />
                  <Title level={4} style={{ margin: '0 0 8px', color: '#0f172a' }}>
                    Hello! I&apos;m your Pathfinder AI Career Assistant
                  </Title>
                  <Paragraph type="secondary" style={{ maxWidth: 520, margin: '0 auto 24px', fontSize: 14 }}>
                    Ask me anything about resumes, technical skills, career paths, interview prep, or searching for
                    verified <strong>full-time</strong> job openings.
                  </Paragraph>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'center' }}>
                    {QUICK_PROMPTS.map((q) => (
                      <Button
                        key={q}
                        size="small"
                        onClick={() => handleSend(q)}
                        style={{ borderRadius: 999, background: '#f8fafc', borderColor: '#cbd5e1' }}
                      >
                        {q}
                      </Button>
                    ))}
                  </div>
                </div>
              ) : (
                <Space direction="vertical" size={16} style={{ width: '100%' }}>
                  {messages.map((msg) => {
                    const isUser = msg.role === 'user'
                    const attachedJobs = msg.metadata?.jobs || []
                    return (
                      <div
                        key={msg.id}
                        style={{
                          display: 'flex',
                          flexDirection: isUser ? 'row-reverse' : 'row',
                          alignItems: 'flex-start',
                          gap: 10,
                        }}
                      >
                        <Avatar
                          size={34}
                          icon={isUser ? <UserOutlined /> : <RobotOutlined />}
                          style={{
                            backgroundColor: isUser ? '#2563eb' : '#0f172a',
                            flexShrink: 0,
                          }}
                        />
                        <div style={{ maxWidth: '80%' }}>
                          <div
                            style={{
                              padding: '12px 16px',
                              borderRadius: 14,
                              background: isUser ? '#2563eb' : '#f8fafc',
                              color: isUser ? '#ffffff' : '#0f172a',
                              border: isUser ? 'none' : '1px solid #e2e8f0',
                              whiteSpace: 'pre-wrap',
                              fontSize: 14,
                              lineHeight: 1.6,
                            }}
                          >
                            {msg.message}
                          </div>

                          {attachedJobs.length > 0 && (
                            <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
                              {attachedJobs.map((j) => {
                                const applyUrl = safeApplicationUrl(j.application_url || null)
                                return (
                                  <Card
                                    key={j.id}
                                    size="small"
                                    style={{ borderRadius: 12, border: '1px solid #dbeafe', background: '#ffffff' }}
                                  >
                                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                                      <div>
                                        <Link to={`/jobs/${j.id}`} style={{ fontWeight: 700, fontSize: 14, color: '#0f172a' }}>
                                          {j.title}
                                        </Link>
                                        <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                                          <BankOutlined style={{ marginRight: 4 }} />
                                          {j.company} · <EnvironmentOutlined style={{ marginLeft: 4, marginRight: 4 }} />
                                          {j.location}
                                        </div>
                                      </div>
                                      <Tag color="green">Full-time</Tag>
                                    </div>
                                    <div style={{ marginTop: 8, display: 'flex', gap: 12 }}>
                                      <Link to={`/jobs/${j.id}`} style={{ fontSize: 12, fontWeight: 600 }}>
                                        View Job Details →
                                      </Link>
                                      {applyUrl && (
                                        <a
                                          href={applyUrl}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          style={{ fontSize: 12, fontWeight: 600, color: '#2563eb' }}
                                        >
                                          Apply <ExportOutlined />
                                        </a>
                                      )}
                                    </div>
                                  </Card>
                                )
                              })}
                            </div>
                          )}
                        </div>
                      </div>
                    )
                  })}

                  {optimisticUserMsg && (
                    <div style={{ display: 'flex', flexDirection: 'row-reverse', alignItems: 'flex-start', gap: 10 }}>
                      <Avatar size={34} icon={<UserOutlined />} style={{ backgroundColor: '#2563eb' }} />
                      <div
                        style={{
                          padding: '12px 16px',
                          borderRadius: 14,
                          background: '#2563eb',
                          color: '#ffffff',
                          fontSize: 14,
                          maxWidth: '80%',
                        }}
                      >
                        {optimisticUserMsg}
                      </div>
                    </div>
                  )}

                  {sendMutation.isPending && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <Avatar size={34} icon={<RobotOutlined />} style={{ backgroundColor: '#0f172a' }} />
                      <div
                        style={{
                          padding: '10px 14px',
                          borderRadius: 14,
                          background: '#f8fafc',
                          border: '1px solid #e2e8f0',
                        }}
                      >
                        <Space size={8}>
                          <Spin size="small" />
                          <Text type="secondary" style={{ fontSize: 13 }}>
                            Thinking with Groq...
                          </Text>
                        </Space>
                      </div>
                    </div>
                  )}
                </Space>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Composer */}
            <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
              <Space.Compact style={{ width: '100%' }}>
                <Input
                  size="large"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onPressEnter={() => handleSend()}
                  disabled={sendMutation.isPending}
                  placeholder="Ask about resumes, skills, or full-time jobs (e.g., 'Find Python developer jobs')..."
                  style={{ borderRadius: '10px 0 0 10px' }}
                />
                <Button
                  type="primary"
                  size="large"
                  icon={<SendOutlined />}
                  loading={sendMutation.isPending}
                  onClick={() => handleSend()}
                  style={{ borderRadius: '0 10px 10px 0', fontWeight: 600 }}
                >
                  Send
                </Button>
              </Space.Compact>
            </div>
          </Card>
        </Col>
      </Row>
    </div>
  )
}

export default Chatbot
