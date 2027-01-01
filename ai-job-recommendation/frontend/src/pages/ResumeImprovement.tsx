import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Input,
  List,
  Row,
  Space,
  Tag,
  Typography,
} from 'antd'
import {
  BulbOutlined,
  CheckCircleOutlined,
  ExclamationCircleOutlined,
  FileTextOutlined,
  RocketOutlined,
  SaveOutlined,
  ThunderboltFilled,
} from '@ant-design/icons'
import { api, errorMessage, get, LONG_REQUEST_TIMEOUT_MS } from '../services/api'
import type { Resume as ResumeType, ResumeImprovement } from '../types'

const { Title, Text, Paragraph } = Typography

export function ResumeImprovement() {
  const cache = useQueryClient()
  const [targetRole, setTargetRole] = useState('')
  const [feedback, setFeedback] = useState<ResumeImprovement | null>(null)

  const resumeQuery = useQuery<ResumeType>({
    queryKey: ['/resumes/analysis'],
    queryFn: () => get<ResumeType>('/resumes/analysis'),
    retry: false,
  })

  const improveMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post<ResumeImprovement>('/resume/improve', {
        resume_id: resumeQuery.data?.id || null,
        target_role: targetRole.trim() || null,
      }, { timeout: LONG_REQUEST_TIMEOUT_MS })
      return res.data
    },
    onSuccess: (data) => {
      setFeedback(data)
      toast.success('Resume improvement suggestions generated!')
    },
    onError: (err) => toast.error(errorMessage(err)),
  })

  const applySummaryMutation = useMutation({
    mutationFn: async () => {
      const a = resumeQuery.data?.analysis
      if (!resumeQuery.data || !a || !feedback) return
      const existingTech = a.technical_skills || a.skills || []
      const mergedTech = Array.from(new Set([...existingTech, ...(feedback.recommended_keywords || []).slice(0, 5)]))
      await api.put('/resume/profile', {
        resume_id: resumeQuery.data.id,
        full_name: a.full_name || 'Not provided',
        college: a.college || 'Not provided',
        current_year: a.current_year || 'Not provided',
        department: a.department || 'Not provided',
        graduation_year: a.graduation_year || 'Not provided',
        cgpa: a.cgpa || 'Not provided',
        email: a.email || 'Not provided',
        phone: a.phone || 'Not provided',
        location: a.location || 'Not provided',
        linkedin_url: a.linkedin_url || 'Not provided',
        github_url: a.github_url || 'Not provided',
        portfolio_url: a.portfolio_url || 'Not provided',
        degree: a.degree || 'Not provided',
        technical_skills: mergedTech,
        soft_skills: a.soft_skills || [],
        skills: Array.from(new Set([...mergedTech, ...(a.soft_skills || [])])),
        educational_qualifications: a.educational_qualifications || a.education || [],
        education: a.educational_qualifications || a.education || [],
        work_experience: a.work_experience || [],
        internships: a.internships || [],
        experience: a.experience || [],
        projects: a.projects || [],
        certifications: a.certifications || [],
        achievements: a.achievements || [],
        summary: feedback.summary_improvements || a.summary || '',
        professional_summary: feedback.summary_improvements || a.professional_summary || a.summary || '',
      })
    },
    onSuccess: () => {
      cache.invalidateQueries({ queryKey: ['/resumes/analysis'] })
      cache.invalidateQueries({ queryKey: ['/users/me/dashboard'] })
      toast.success('Approved summary & keywords saved to your reviewed profile!')
    },
    onError: (err) => toast.error(errorMessage(err)),
  })

  const resume = resumeQuery.data

  return (
    <div style={{ maxWidth: 1160, margin: '0 auto', padding: '16px 8px 48px' }}>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          marginBottom: 24,
          paddingBottom: 16,
          borderBottom: '1px solid #e2e8f0',
          flexWrap: 'wrap',
          gap: 16,
        }}
      >
        <div>
          <Text strong style={{ fontSize: 12, color: '#2563eb', textTransform: 'uppercase', letterSpacing: 1 }}>
            Groq AI Resume Coach
          </Text>
          <Title level={2} style={{ margin: '4px 0 0', fontWeight: 800, color: '#0f172a' }}>
            Resume Improvement Suggestions
          </Title>
          <Text type="secondary" style={{ fontSize: 13 }}>
            Review AI-powered strengths, missing details, project rewrites, and full-time ATS keywords before applying changes.
          </Text>
        </div>

        <Link to="/resume">
          <Button icon={<FileTextOutlined />} style={{ borderRadius: 8 }}>
            Back to Resume Analyzer
          </Button>
        </Link>
      </div>

      {!resume?.analysis ? (
        <Card style={{ borderRadius: 16, textAlign: 'center', padding: '40px 16px' }}>
          <Empty
            description={
              <div>
                <Text strong style={{ fontSize: 16, display: 'block' }}>
                  No analyzed resume found
                </Text>
                <Text type="secondary">
                  Upload and analyze a PDF or DOCX resume first to receive personalized improvement suggestions.
                </Text>
              </div>
            }
          >
            <Link to="/resume">
              <Button type="primary" style={{ borderRadius: 8, marginTop: 12 }}>
                Upload Resume Now
              </Button>
            </Link>
          </Empty>
        </Card>
      ) : (
        <Space direction="vertical" size={20} style={{ width: '100%' }}>
          <Card style={{ borderRadius: 16, border: '1px solid #e2e8f0' }}>
            <Row gutter={[16, 16]} align="middle">
              <Col xs={24} md={16}>
                <Text strong style={{ display: 'block', marginBottom: 6 }}>
                  Target Full-Time Role (Optional)
                </Text>
                <Input
                  size="large"
                  value={targetRole}
                  onChange={(e) => setTargetRole(e.target.value)}
                  placeholder="e.g. Full-time Backend Python Developer, Full Stack Engineer..."
                  style={{ borderRadius: 8 }}
                />
              </Col>
              <Col xs={24} md={8} style={{ display: 'flex', alignItems: 'flex-end', paddingTop: 22 }}>
                <Button
                  type="primary"
                  size="large"
                  block
                  icon={<ThunderboltFilled />}
                  loading={improveMutation.isPending}
                  onClick={() => improveMutation.mutate()}
                  style={{ borderRadius: 10, fontWeight: 600 }}
                >
                  Analyze &amp; Suggest Improvements
                </Button>
              </Col>
            </Row>
          </Card>

          {feedback && (
            <>
              {feedback.quality_feedback && (
                <Alert
                  type="info"
                  showIcon
                  icon={<RocketOutlined />}
                  message="Overall Quality Assessment"
                  description={feedback.quality_feedback}
                  style={{ borderRadius: 14 }}
                />
              )}

              <Row gutter={[20, 20]}>
                <Col xs={24} md={12}>
                  <Card
                    title={
                      <Space>
                        <CheckCircleOutlined style={{ color: '#059669' }} />
                        <span>Resume Strengths</span>
                      </Space>
                    }
                    style={{ borderRadius: 16, height: '100%' }}
                  >
                    <List
                      dataSource={feedback.strengths}
                      locale={{ emptyText: 'No strengths noted.' }}
                      renderItem={(item) => <List.Item>• {item}</List.Item>}
                    />
                  </Card>
                </Col>

                <Col xs={24} md={12}>
                  <Card
                    title={
                      <Space>
                        <ExclamationCircleOutlined style={{ color: '#d97706' }} />
                        <span>Missing Information &amp; Gaps</span>
                      </Space>
                    }
                    style={{ borderRadius: 16, height: '100%' }}
                  >
                    <List
                      dataSource={feedback.missing_information}
                      locale={{ emptyText: 'No critical sections missing.' }}
                      renderItem={(item) => <List.Item>• {item}</List.Item>}
                    />
                  </Card>
                </Col>

                <Col xs={24} md={12}>
                  <Card
                    title={
                      <Space>
                        <BulbOutlined style={{ color: '#2563eb' }} />
                        <span>Weak Descriptions to Strengthen</span>
                      </Space>
                    }
                    style={{ borderRadius: 16, height: '100%' }}
                  >
                    <List
                      dataSource={feedback.weak_descriptions}
                      locale={{ emptyText: 'Descriptions look clear.' }}
                      renderItem={(item) => <List.Item>• {item}</List.Item>}
                    />
                  </Card>
                </Col>

                <Col xs={24} md={12}>
                  <Card title="Project Description Suggestions" style={{ borderRadius: 16, height: '100%' }}>
                    <List
                      dataSource={feedback.project_suggestions}
                      locale={{ emptyText: 'No project rewrite suggestions.' }}
                      renderItem={(item) => <List.Item>• {item}</List.Item>}
                    />
                  </Card>
                </Col>
              </Row>

              <Card title="Suggested Summary &amp; Full-Time Keywords" style={{ borderRadius: 16 }}>
                <Space direction="vertical" size={16} style={{ width: '100%' }}>
                  <div>
                    <Text strong style={{ display: 'block', marginBottom: 6 }}>
                      Improved Professional Summary (Review Before Applying)
                    </Text>
                    <Paragraph
                      style={{
                        background: '#f8fafc',
                        padding: 14,
                        borderRadius: 10,
                        border: '1px solid #e2e8f0',
                        margin: 0,
                      }}
                    >
                      {feedback.summary_improvements || 'No summary rewrite suggested.'}
                    </Paragraph>
                  </div>

                  <div>
                    <Text strong style={{ display: 'block', marginBottom: 8 }}>
                      Skill Improvements
                    </Text>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      {feedback.skill_improvements.map((s) => (
                        <Tag key={s} color="purple">
                          {s}
                        </Tag>
                      ))}
                    </div>
                  </div>

                  <div>
                    <Text strong style={{ display: 'block', marginBottom: 8 }}>
                      Relevant Full-Time ATS Keywords
                    </Text>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      {feedback.recommended_keywords.map((k) => (
                        <Tag key={k} color="blue">
                          {k}
                        </Tag>
                      ))}
                    </div>
                  </div>

                  <div>
                    <Button
                      type="primary"
                      icon={<SaveOutlined />}
                      loading={applySummaryMutation.isPending}
                      onClick={() => applySummaryMutation.mutate()}
                      style={{ borderRadius: 8, fontWeight: 600 }}
                    >
                      Approve &amp; Apply Suggested Summary to Profile
                    </Button>
                  </div>
                </Space>
              </Card>
            </>
          )}
        </Space>
      )}
    </div>
  )
}

export default ResumeImprovement
