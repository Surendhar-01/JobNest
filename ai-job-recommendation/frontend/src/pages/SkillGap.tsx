import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Input,
  Row,
  Select,
  Space,
  Tag,
  Timeline,
  Typography,
} from 'antd'
import {
  BookOutlined,
  CheckCircleFilled,
  ExperimentOutlined,
  PlusCircleOutlined,
  ThunderboltFilled,
} from '@ant-design/icons'
import { api, errorMessage, get, LONG_REQUEST_TIMEOUT_MS } from '../services/api'
import type { Job, Page, SkillGapAnalysis } from '../types'

const { Title, Text, Paragraph } = Typography

const POPULAR_ROLES = [
  'Java Developer',
  'Python Developer',
  'Full Stack Developer',
  'Frontend Developer',
  'Data Analyst',
  'Machine Learning Engineer',
]

export function SkillGap() {
  const [params] = useSearchParams()
  const cache = useQueryClient()

  const [selectedJobId, setSelectedJobId] = useState<string>(params.get('job_id') || '')
  const [targetRole, setTargetRole] = useState<string>('')
  const [currentAnalysis, setCurrentAnalysis] = useState<SkillGapAnalysis | null>(null)

  const jobsQuery = useQuery<Page<Job>>({
    queryKey: ['/jobs', 'skill-gap-select'],
    queryFn: () => get<Page<Job>>('/jobs', { page: 1, page_size: 50 }),
  })

  const historyQuery = useQuery<{ items: SkillGapAnalysis[] }>({
    queryKey: ['/skills/gap-analysis'],
    queryFn: () => get<{ items: SkillGapAnalysis[] }>('/skills/gap-analysis'),
  })

  const analyzeMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post<SkillGapAnalysis>('/skills/analyze', {
        job_id: selectedJobId || null,
        target_role: targetRole.trim() || null,
      }, { timeout: LONG_REQUEST_TIMEOUT_MS })
      return res.data
    },
    onSuccess: (data) => {
      setCurrentAnalysis(data)
      cache.invalidateQueries({ queryKey: ['/skills/gap-analysis'] })
      toast.success('Skill gap analysis completed!')
    },
    onError: (err) => toast.error(errorMessage(err)),
  })

  const active = currentAnalysis || historyQuery.data?.items?.[0] || null

  return (
    <div style={{ maxWidth: 1180, margin: '0 auto', padding: '16px 8px 48px' }}>
      <div
        style={{
          marginBottom: 24,
          paddingBottom: 16,
          borderBottom: '1px solid #e2e8f0',
        }}
      >
        <Text strong style={{ fontSize: 12, color: '#2563eb', textTransform: 'uppercase', letterSpacing: 1 }}>
          Groq Skill Gap Advisor · Full-Time Roles
        </Text>
        <Title level={2} style={{ margin: '4px 0 0', fontWeight: 800, color: '#0f172a' }}>
          AI Skill Gap Analysis &amp; Learning Roadmap
        </Title>
        <Text type="secondary" style={{ fontSize: 13 }}>
          Compare your verified profile and resume skills against a target full-time job or role to get a prioritized learning roadmap.
        </Text>
      </div>

      {/* Selector Card */}
      <Card style={{ borderRadius: 16, border: '1px solid #e2e8f0', marginBottom: 24 }}>
        <Row gutter={[16, 16]} align="bottom">
          <Col xs={24} md={10}>
            <Text strong style={{ display: 'block', marginBottom: 6 }}>
              Select a Verified Full-Time Job
            </Text>
            <Select
              size="large"
              allowClear
              showSearch
              optionFilterProp="label"
              value={selectedJobId || undefined}
              onChange={(val) => setSelectedJobId(val || '')}
              placeholder="Choose a full-time job from database..."
              style={{ width: '100%' }}
              options={(jobsQuery.data?.items || []).map((j) => ({
                label: `${j.title} — ${j.company}`,
                value: j.id,
              }))}
            />
          </Col>

          <Col xs={24} md={8}>
            <Text strong style={{ display: 'block', marginBottom: 6 }}>
              Or Specify a Target Full-Time Role
            </Text>
            <Input
              size="large"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
              placeholder="e.g. Java Developer, Data Analyst"
              style={{ borderRadius: 8 }}
            />
          </Col>

          <Col xs={24} md={6}>
            <Button
              type="primary"
              size="large"
              block
              icon={<ThunderboltFilled />}
              loading={analyzeMutation.isPending}
              disabled={!selectedJobId && !targetRole.trim()}
              onClick={() => analyzeMutation.mutate()}
              style={{ borderRadius: 10, fontWeight: 600 }}
            >
              Analyze Skill Gap
            </Button>
          </Col>
        </Row>

        <div style={{ marginTop: 12, display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            Quick roles:
          </Text>
          {POPULAR_ROLES.map((r) => (
            <Tag
              key={r}
              color="blue"
              style={{ cursor: 'pointer' }}
              onClick={() => {
                setSelectedJobId('')
                setTargetRole(r)
              }}
            >
              {r}
            </Tag>
          ))}
        </div>
      </Card>

      {!active ? (
        <Card style={{ borderRadius: 16, textAlign: 'center', padding: '40px 16px' }}>
          <Empty description="Select a verified full-time job or enter a target role to generate your skill gap roadmap." />
        </Card>
      ) : (
        <Space direction="vertical" size={20} style={{ width: '100%' }}>
          <Alert
            type="info"
            showIcon
            icon={<ExperimentOutlined />}
            message={`Target Role: ${active.target_role}`}
            description={active.explanation}
            style={{ borderRadius: 14 }}
          />

          <Row gutter={[16, 16]}>
            <Col xs={24} md={8}>
              <Card title="Your Verified Skills" style={{ borderRadius: 16, height: '100%' }}>
                {active.existing_skills.length > 0 ? (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {active.existing_skills.map((s) => (
                      <Tag key={s} color="blue">
                        {s}
                      </Tag>
                    ))}
                  </div>
                ) : (
                  <Text type="secondary">Add skills to your profile or analyze a resume first.</Text>
                )}
              </Card>
            </Col>

            <Col xs={24} md={8}>
              <Card title="Matching Skills" style={{ borderRadius: 16, height: '100%' }}>
                {active.matching_skills.length > 0 ? (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {active.matching_skills.map((s) => (
                      <Tag key={s} color="success" icon={<CheckCircleFilled />}>
                        {s}
                      </Tag>
                    ))}
                  </div>
                ) : (
                  <Text type="secondary">No direct overlap found yet.</Text>
                )}
              </Card>
            </Col>

            <Col xs={24} md={8}>
              <Card title="Missing Skills to Learn" style={{ borderRadius: 16, height: '100%' }}>
                {active.missing_skills.length > 0 ? (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                    {active.missing_skills.map((s) => (
                      <Tag key={s} color="warning" icon={<PlusCircleOutlined />}>
                        {s}
                      </Tag>
                    ))}
                  </div>
                ) : (
                  <Text type="secondary">You already meet all listed skill requirements!</Text>
                )}
              </Card>
            </Col>
          </Row>

          {/* Learning Roadmap */}
          <Card
            title={
              <Space>
                <BookOutlined style={{ color: '#2563eb' }} />
                <span>Recommended Learning Order &amp; Resources</span>
              </Space>
            }
            style={{ borderRadius: 16 }}
          >
            {active.learning_roadmap.length > 0 ? (
              <Timeline
                items={active.learning_roadmap
                  .slice()
                  .sort((a, b) => a.recommended_order - b.recommended_order)
                  .map((step) => ({
                    color: step.priority === 'High' ? 'red' : step.priority === 'Medium' ? 'blue' : 'green',
                    children: (
                      <div>
                        <Space wrap style={{ marginBottom: 4 }}>
                          <Text strong style={{ fontSize: 15 }}>
                            {step.recommended_order}. {step.skill}
                          </Text>
                          <Tag color={step.priority === 'High' ? 'error' : step.priority === 'Medium' ? 'processing' : 'default'}>
                            {step.priority} Priority
                          </Tag>
                        </Space>
                        <Paragraph style={{ margin: '4px 0 6px', color: '#475569', fontSize: 13 }}>
                          {step.why_important}
                        </Paragraph>
                        {step.resources?.length > 0 && (
                          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                            {step.resources.map((res) => (
                              <Tag key={res} color="cyan">
                                {res}
                              </Tag>
                            ))}
                          </div>
                        )}
                      </div>
                    ),
                  }))}
              />
            ) : (
              <Text type="secondary">No missing skills to schedule.</Text>
            )}
          </Card>

          {/* Past Analyses */}
          {(historyQuery.data?.items?.length || 0) > 1 && (
            <Card title="Recent Skill Gap Analyses" style={{ borderRadius: 16 }}>
              <Space direction="vertical" size={8} style={{ width: '100%' }}>
                {(historyQuery.data?.items || []).slice(0, 5).map((item) => (
                  <div
                    key={item.id}
                    onClick={() => setCurrentAnalysis(item)}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      padding: '10px 14px',
                      borderRadius: 10,
                      background: active.id === item.id ? '#eff6ff' : '#f8fafc',
                      border: `1px solid ${active.id === item.id ? '#bfdbfe' : '#e2e8f0'}`,
                      cursor: 'pointer',
                    }}
                  >
                    <Text strong>{item.target_role}</Text>
                    <Space>
                      <Tag color="success">{item.matching_skills.length} matched</Tag>
                      <Tag color="warning">{item.missing_skills.length} missing</Tag>
                    </Space>
                  </div>
                ))}
              </Space>
            </Card>
          )}
        </Space>
      )}
    </div>
  )
}

export default SkillGap
